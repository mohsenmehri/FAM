#!/usr/bin/env python3
"""
Phase 5.1 — Script 04: 7-Family Feature Audit (Task 7), Profit Concentration & Stability (Task 9),
Statistical Validation — Fisher Exact + 10k IID/Block Bootstrap + CIs (Task 10),
and Multi-Dimensional Sensitivity Analysis — Year, Direction, ATR Regime, Gann Status (Task 12).

Outputs:
  - FAM_Phase_5_1_Statistical_Validation.csv (top-level required deliverable)
  - results/04_feature_audit_fourway_summary.csv
  - results/04_feature_tp_vs_stop_discrimination.csv
  - results/04_profit_concentration_and_stability.csv
  - results/04_loyo_sensitivity.csv
  - results/04_sensitivity_direction_atr_gann.csv
  - results/04_statistical_validation_detail.json
"""
from __future__ import annotations

import json
import math
import pathlib
from typing import Dict, Any, List, Tuple

import numpy as np
import pandas as pd
from scipy import stats

REPO_ROOT = pathlib.Path("/home/user/FAM")
OUT_DIR = REPO_ROOT / "FAM_Phase_5_1_Four_Way_Audit"
RES_DIR = OUT_DIR / "results"
CACHE_DIR = pathlib.Path("/tmp/fam_p51_cache")

RUNS = ["T00", "T02", "T01", "T05"]
SEED = 20260501
N_BOOT = 10_000


def wilson_ci(k: int, n: int, z: float = 1.959963984540054) -> Tuple[float, float]:
    if n <= 0:
        return (0.0, 0.0)
    p = k / n
    denom = 1.0 + z * z / n
    center = (p + z * z / (2.0 * n)) / denom
    half = (z * math.sqrt((p * (1.0 - p) + z * z / (4.0 * n)) / n)) / denom
    return (max(0.0, center - half), min(1.0, center + half))


def newcombe_wilson_diff_ci(k1: int, n1: int, k2: int, n2: int, z: float = 1.959963984540054) -> Tuple[float, float]:
    """Newcombe (1998) Method 10 hybrid Wilson 95% CI for p1 - p2."""
    l1, u1 = wilson_ci(k1, n1, z)
    l2, u2 = wilson_ci(k2, n2, z)
    p1 = k1 / n1
    p2 = k2 / n2
    diff = p1 - p2
    lo = diff - math.sqrt((p1 - l1) ** 2 + (u2 - p2) ** 2)
    hi = diff + math.sqrt((u1 - p1) ** 2 + (p2 - l2) ** 2)
    return (lo, hi)


def holm_adjust(pvals: List[float]) -> List[float]:
    m = len(pvals)
    order = np.argsort(pvals)
    adj = np.empty(m, dtype=float)
    running = 0.0
    for rank, idx in enumerate(order):
        val = (m - rank) * pvals[idx]
        running = max(running, val)
        adj[idx] = min(1.0, running)
    return adj.tolist()


def bh_fdr_adjust(pvals: List[float]) -> List[float]:
    m = len(pvals)
    order = np.argsort(pvals)
    adj = np.empty(m, dtype=float)
    running = 1.0
    for rank in range(m - 1, -1, -1):
        idx = order[rank]
        val = pvals[idx] * m / (rank + 1)
        running = min(running, val)
        adj[idx] = min(1.0, running)
    return adj.tolist()


def gini_coeff(x: np.ndarray) -> float:
    x = np.asarray(x, dtype=float)
    x = x[x > 0]
    if len(x) == 0:
        return 0.0
    x = np.sort(x)
    n = len(x)
    cum = np.cumsum(x)
    return float((n + 1 - 2.0 * np.sum(cum) / cum[-1]) / n)


def load_enriched_run(run_code: str) -> pd.DataFrame:
    rdir = CACHE_DIR / run_code
    sg = pd.read_csv(sorted(rdir.glob("Phase5_SignalGate_*.csv"))[0], encoding="utf-8-sig")
    lb = pd.read_csv(sorted(rdir.glob("RX_*_Labels.csv"))[0], encoding="utf-8-sig")
    feat_cols = [
        "SetupID", "Direction",
        "M1_RSI", "M5_RSI", "M15_RSI", "H1_RSI", "H4_RSI",
        "M1_ADX", "M5_ADX", "M15_ADX", "M30_ADX", "H1_ADX", "H4_ADX",
        "M1_ATR", "M5_ATR", "M15_ATR", "H1_ATR", "H4_ATR", "M1_ATRRegime",
        "M1_DIPlus", "M1_DIMinus", "M5_DIPlus", "M5_DIMinus", "M15_DIPlus", "M15_DIMinus",
        "M30_DIPlus", "M30_DIMinus", "H1_DIPlus", "H1_DIMinus", "H4_DIPlus", "H4_DIMinus",
        "M5_DIGap", "M15_DIGap", "MTFDIAlign",
        "CounterEMA200", "MTFEMA200Align",
        "M1_EMA200DistATR", "M5_EMA200DistATR", "M15_EMA200DistATR", "H1_EMA200DistATR", "H4_EMA200DistATR",
        "RoomAgainstATR_H1", "RoomAgainstATR_H4", "RoomWithATR_H4",
    ]
    ft = pd.read_csv(sorted(rdir.glob("RX_*_Features.csv"))[0], encoding="utf-8-sig", usecols=feat_cols)
    spr = pd.read_csv(
        sorted(rdir.glob("StepPlacementResearch_*.csv"))[0],
        skiprows=1,
        encoding="utf-8-sig",
        usecols=["SetupID", "StepNo", "BaseATRDistance"],
    )
    spr1 = spr[spr["StepNo"] == 1][["SetupID", "BaseATRDistance"]].drop_duplicates("SetupID")

    is_buy = ft["Direction"].astype(str).str.upper() == "BUY"
    di_cnt = np.zeros(len(ft), dtype=int)
    for tf in ["M1", "M5", "M15", "M30", "H1", "H4"]:
        di_cnt += np.where(is_buy, (ft[f"{tf}_DIMinus"] > ft[f"{tf}_DIPlus"]).astype(int), (ft[f"{tf}_DIPlus"] > ft[f"{tf}_DIMinus"]).astype(int))
    ft["DI_AgainstCount"] = di_cnt

    sg_open = sg[sg["ExecutionStatus"] == "OPENED"].copy()
    sg_open["SetupID"] = sg_open["SetupID"].astype(int)
    lb["SetupID"] = lb["SetupID"].astype(int)
    ft["SetupID"] = ft["SetupID"].astype(int)
    spr1["SetupID"] = spr1["SetupID"].astype(int)

    m = sg_open[
        ["SetupID", "SignalID", "DecisionTime", "Direction", "RSI_M5_Slope5", "GannDirection", "GannAligned", "ATR_M1", "RiskScore", "Gann_M15_BarsUsed"]
    ].merge(
        lb[["SetupID", "Step1FillTime", "CloseTime", "MaxStep", "FinalEvent", "FinalProfit", "IsCensored", "MFEMoney", "MAEMoney"]],
        on="SetupID",
        how="inner",
    ).merge(
        ft.drop(columns=["Direction"]), on="SetupID", how="left"
    ).merge(spr1, on="SetupID", how="left")

    m["DecisionDT"] = pd.to_datetime(m["DecisionTime"], format="%Y.%m.%d %H:%M:%S")
    m["CloseDT"] = pd.to_datetime(m["CloseTime"], format="%Y.%m.%d %H:%M:%S", errors="coerce")
    m["Year"] = m["DecisionDT"].dt.year
    m["YearMonth"] = m["DecisionDT"].dt.strftime("%Y-%m")
    # Numeric Gann direction (+1 BULL, -1 BEAR, 0 otherwise)
    m["GannDir_Num"] = m["GannDirection"].astype(str).str.upper().map({"BULL": 1.0, "BEAR": -1.0}).fillna(0.0)
    # Direction-signed EMA200 distance: positive = favorable side of EMA200, negative = counter-EMA200
    dir_s = np.where(m["Direction"] == "BUY", 1.0, -1.0)
    m["Dir_M5_EMA200DistATR"] = dir_s * m["M5_EMA200DistATR"]
    m["Dir_M15_EMA200DistATR"] = dir_s * m["M15_EMA200DistATR"]
    m["Abs_M5_EMA200DistATR"] = np.abs(m["M5_EMA200DistATR"])
    m["IsStop"] = (m["FinalEvent"] == "STOP").astype(int)
    m["IsStep4Plus"] = (m["MaxStep"] >= 4).astype(int)
    m["IsStep5"] = (m["MaxStep"] >= 5).astype(int)
    return m.sort_values("SetupID").reset_index(drop=True)


def run_task7_feature_audit(data: Dict[str, pd.DataFrame]) -> None:
    """Task 7: 7-family feature audit (RSI, Gann, ADX, DI, EMA200, ATR, RoomAgainstATR_H4)."""
    feature_specs = [
        ("RSI", "RSI_M5_Slope5", "Directional M5 RSI 5-bar Slope (Gate B1)"),
        ("RSI", "M5_RSI", "M5 RSI(14)"),
        ("RSI", "M15_RSI", "M15 RSI(14)"),
        ("RSI", "H1_RSI", "H1 RSI(14)"),
        ("RSI", "H4_RSI", "H4 RSI(14)"),
        ("Gann", "GannAligned", "Gann M15 Aligned Flag (0/1)"),
        ("Gann", "GannDir_Num", "Gann M15 Direction (+1 BULL / -1 BEAR)"),
        ("ADX", "M1_ADX", "M1 ADX(14)"),
        ("ADX", "M5_ADX", "M5 ADX(14)"),
        ("ADX", "M15_ADX", "M15 ADX(14)"),
        ("ADX", "H1_ADX", "H1 ADX(14)"),
        ("ADX", "H4_ADX", "H4 ADX(14)"),
        ("DI", "DI_AgainstCount", "Count of TFs (M1..H4) with DI Against Setup (0..6)"),
        ("DI", "MTFDIAlign", "MTF DI Alignment Score (RX_Features)"),
        ("DI", "M5_DIGap", "M5 DI+ minus DI- Gap"),
        ("DI", "M15_DIGap", "M15 DI+ minus DI- Gap"),
        ("EMA200", "CounterEMA200", "Counter-EMA200 Entry Flag (0/1)"),
        ("EMA200", "MTFEMA200Align", "MTF EMA200 Alignment Score"),
        ("EMA200", "Dir_M5_EMA200DistATR", "Direction-Signed M5 EMA200 Distance (ATR)"),
        ("EMA200", "Dir_M15_EMA200DistATR", "Direction-Signed M15 EMA200 Distance (ATR)"),
        ("EMA200", "H4_EMA200DistATR", "H4 EMA200 Distance (ATR)"),
        ("ATR", "ATR_M1", "M1 ATR at Signal Gate (USD)"),
        ("ATR", "BaseATRDistance", "Step-1 Grid BaseATRDistance D (USD)"),
        ("ATR", "M1_ATRRegime", "M1 ATR Regime Ratio (Current/Baseline)"),
        ("ATR", "M5_ATR", "M5 ATR (USD)"),
        ("ATR", "M15_ATR", "M15 ATR (USD)"),
        ("ATR", "H4_ATR", "H4 ATR (USD)"),
        ("RoomAgainstATR_H4", "RoomAgainstATR_H4", "Room Against Entry in H4 ATR Units"),
        ("RoomAgainstATR_H4", "RoomAgainstATR_H1", "Room Against Entry in H1 ATR Units"),
        ("RoomAgainstATR_H4", "RoomWithATR_H4", "Room With Entry in H4 ATR Units"),
    ]

    summary_rows: List[Dict[str, Any]] = []
    disc_rows: List[Dict[str, Any]] = []

    for fam, col, desc in feature_specs:
        row_s: Dict[str, Any] = {"Family": fam, "Feature": col, "Description": desc}
        for r in RUNS:
            comp = data[r][data[r]["IsCensored"] == 0]
            s = comp[col].dropna().astype(float)
            row_s[f"{r}_Mean"] = round(float(s.mean()), 4)
            row_s[f"{r}_Median"] = round(float(s.median()), 4)
            row_s[f"{r}_IQR"] = round(float(s.quantile(0.75) - s.quantile(0.25)), 4)

            # TP vs STOP and Step4+ vs Step1-3 discrimination
            s_tp = comp.loc[comp["FinalEvent"] == "TP", col].dropna().astype(float)
            s_st = comp.loc[comp["FinalEvent"] == "STOP", col].dropna().astype(float)
            if len(s_tp) > 0 and len(s_st) > 0:
                u_stat, p_val = stats.mannwhitneyu(s_st, s_tp, alternative="two-sided")
                auc_stop = float(u_stat / (len(s_st) * len(s_tp)))
                rb_r = 2.0 * auc_stop - 1.0  # positive => higher feature value associated with STOP
            else:
                p_val, auc_stop, rb_r = 1.0, 0.5, 0.0

            s_s4 = comp.loc[comp["IsStep4Plus"] == 1, col].dropna().astype(float)
            s_lt4 = comp.loc[comp["IsStep4Plus"] == 0, col].dropna().astype(float)
            if len(s_s4) > 0 and len(s_lt4) > 0:
                u4, p4 = stats.mannwhitneyu(s_s4, s_lt4, alternative="two-sided")
                auc_s4 = float(u4 / (len(s_s4) * len(s_lt4)))
            else:
                p4, auc_s4 = 1.0, 0.5

            disc_rows.append({
                "Run": r,
                "Family": fam,
                "Feature": col,
                "TP_Mean": round(float(s_tp.mean()), 4),
                "TP_Median": round(float(s_tp.median()), 4),
                "STOP_Mean": round(float(s_st.mean()), 4),
                "STOP_Median": round(float(s_st.median()), 4),
                "STOP_Minus_TP_Mean": round(float(s_st.mean() - s_tp.mean()), 4),
                "AUC_STOP": round(auc_stop, 4),
                "Abs_AUC_Deviation": round(abs(auc_stop - 0.5), 4),
                "RankBiserial_r_STOP": round(rb_r, 4),
                "MWU_p_STOP": float(p_val),
                "AUC_Step4Plus": round(auc_s4, 4),
                "MWU_p_Step4Plus": float(p4),
            })

        row_s["T05_minus_T02_Mean"] = round(row_s["T05_Mean"] - row_s["T02_Mean"], 4)
        row_s["T05_minus_T00_Mean"] = round(row_s["T05_Mean"] - row_s["T00_Mean"], 4)
        summary_rows.append(row_s)

    df_fs = pd.DataFrame(summary_rows)
    df_fd = pd.DataFrame(disc_rows)
    df_fs.to_csv(RES_DIR / "04_feature_audit_fourway_summary.csv", index=False)
    df_fd.to_csv(RES_DIR / "04_feature_tp_vs_stop_discrimination.csv", index=False)

    print("\n" + "=" * 110)
    print("[04] TASK 7 — TOP STOP-DISCRIMINATING FEATURES INSIDE T05 (Completed N=3,457, STOP=43)")
    print("=" * 110)
    t05_d = df_fd[df_fd["Run"] == "T05"].sort_values("Abs_AUC_Deviation", ascending=False).head(15)
    print(t05_d[["Family", "Feature", "TP_Mean", "STOP_Mean", "AUC_STOP", "RankBiserial_r_STOP", "MWU_p_STOP", "AUC_Step4Plus"]].to_string(index=False))

    print("\n[04] KEY PORTFOLIO DISTRIBUTION SHIFT ACROSS T00 / T02 / T01 / T05:")
    key_feats = ["RSI_M5_Slope5", "GannAligned", "ATR_M1", "BaseATRDistance", "M5_ADX", "DI_AgainstCount", "CounterEMA200", "RoomAgainstATR_H4"]
    print(df_fs[df_fs["Feature"].isin(key_feats)][["Family", "Feature", "T00_Mean", "T02_Mean", "T01_Mean", "T05_Mean", "T05_minus_T02_Mean"]].to_string(index=False))


def run_task9_concentration_and_stability(data: Dict[str, pd.DataFrame]) -> None:
    """Task 9: Profit concentration, Ex-Top 10 / Ex-Top 20 wins, worst stops, LOYO & rolling stability."""
    conc_rows: List[Dict[str, Any]] = []
    loyo_rows: List[Dict[str, Any]] = []

    for r in RUNS:
        comp = data[r][data[r]["IsCensored"] == 0].copy().sort_values(["CloseDT", "SetupID"])
        pnl = comp["FinalProfit"].to_numpy(dtype=float)
        wins = np.sort(pnl[pnl > 0])[::-1]
        losses = np.sort(pnl[pnl < 0])  # most negative first

        gp = float(wins.sum())
        gl = float(losses.sum())
        net = float(pnl.sum())
        pf = gp / abs(gl)

        def ex_top(k: int) -> Tuple[float, float, float, float]:
            top_sum = float(wins[:k].sum())
            gp_ex = gp - top_sum
            net_ex = net - top_sum
            pf_ex = gp_ex / abs(gl) if gl < 0 else float("inf")
            return top_sum, 100.0 * top_sum / gp, net_ex, pf_ex

        t1_s, t1_sh, _, _ = ex_top(1)
        t5_s, t5_sh, n_ex5, pf_ex5 = ex_top(5)
        t10_s, t10_sh, n_ex10, pf_ex10 = ex_top(10)
        t20_s, t20_sh, n_ex20, pf_ex20 = ex_top(20)
        t50_s, t50_sh, n_ex50, pf_ex50 = ex_top(50)
        k1pct = max(1, int(round(0.01 * len(wins))))
        t1p_s, t1p_sh, n_ex1p, pf_ex1p = ex_top(k1pct)

        # How many of Top 20 wins happened in 2026?
        top20_df = comp.nlargest(20, "FinalProfit")
        top10_df = comp.nlargest(10, "FinalProfit")
        top10_in_2026 = int((top10_df["Year"] == 2026).sum())
        top20_in_2026 = int((top20_df["Year"] == 2026).sum())

        # Worst 5 / 10 losses share of Gross Loss
        w5_loss = float(losses[:5].sum())
        w10_loss = float(losses[:10].sum())

        # Yearly stability (2014-2026 & 2014-2025)
        yr_pnl = comp.groupby("Year")["FinalProfit"].sum()
        pos_yrs_all = int((yr_pnl > 0).sum())
        pos_yrs_ex26 = int((yr_pnl.loc[yr_pnl.index <= 2025] > 0).sum())

        # Monthly & rolling 12M / 24M stability
        comp["MonthPeriod"] = comp["DecisionDT"].dt.to_period("M")
        all_months = pd.period_range("2014-01", "2026-08", freq="M")
        m_pnl = comp.groupby("MonthPeriod")["FinalProfit"].sum().reindex(all_months, fill_value=0.0)
        pos_months_pct = 100.0 * float((m_pnl > 0).mean())
        r12 = m_pnl.rolling(12).sum().dropna()
        r24 = m_pnl.rolling(24).sum().dropna()
        r12_pos_pct = 100.0 * float((r12 > 0).mean())
        r24_pos_pct = 100.0 * float((r24 > 0).mean())
        monthly_sharpe_like = float(m_pnl.mean() / m_pnl.std(ddof=1) * math.sqrt(12)) if m_pnl.std(ddof=1) > 0 else 0.0

        # Leave-One-Year-Out (LOYO)
        loyo_nets = []
        loyo_pfs = []
        for yr in range(2014, 2027):
            sub = comp[comp["Year"] != yr]
            s_gp = float(sub.loc[sub["FinalProfit"] > 0, "FinalProfit"].sum())
            s_gl = float(sub.loc[sub["FinalProfit"] < 0, "FinalProfit"].sum())
            s_net = float(sub["FinalProfit"].sum())
            s_pf = s_gp / abs(s_gl) if s_gl < 0 else float("inf")
            loyo_nets.append((yr, s_net))
            loyo_pfs.append((yr, s_pf))
            loyo_rows.append({
                "Run": r,
                "Excluded_Year": yr,
                "LOYO_Completed": int(len(sub)),
                "LOYO_STOP": int((sub["FinalEvent"] == "STOP").sum()),
                "LOYO_Net_USD": round(s_net, 2),
                "LOYO_PF": round(s_pf, 6),
                "Delta_vs_Full_Net_USD": round(s_net - net, 2),
            })

        worst_loyo_yr, worst_loyo_net = min(loyo_nets, key=lambda x: x[1])
        best_loyo_yr, best_loyo_net = max(loyo_nets, key=lambda x: x[1])
        loyo_pos_cnt = sum(1 for _, v in loyo_nets if v > 0)

        conc_rows.append({
            "Run": r,
            "Completed_N": int(len(comp)),
            "Positive_Wins_N": int(len(wins)),
            "Gross_Profit_USD": round(gp, 2),
            "Gross_Loss_USD": round(gl, 2),
            "Net_PnL_Completed_USD": round(net, 2),
            "PF_Completed": round(pf, 6),
            "Gini_Positive_Wins": round(gini_coeff(wins), 4),
            "Top1_Win_USD": round(t1_s, 2),
            "Top1_Win_Share_GP_Pct": round(t1_sh, 2),
            "Top5_Wins_USD": round(t5_s, 2),
            "Top5_Wins_Share_GP_Pct": round(t5_sh, 2),
            "Net_Ex_Top5_USD": round(n_ex5, 2),
            "PF_Ex_Top5": round(pf_ex5, 6),
            "Top10_Wins_USD": round(t10_s, 2),
            "Top10_Wins_Share_GP_Pct": round(t10_sh, 2),
            "Top10_Wins_In_2026_Count": top10_in_2026,
            "Net_Ex_Top10_USD": round(n_ex10, 2),
            "PF_Ex_Top10": round(pf_ex10, 6),
            "Top20_Wins_USD": round(t20_s, 2),
            "Top20_Wins_Share_GP_Pct": round(t20_sh, 2),
            "Top20_Wins_In_2026_Count": top20_in_2026,
            "Net_Ex_Top20_USD": round(n_ex20, 2),
            "PF_Ex_Top20": round(pf_ex20, 6),
            "Top50_Wins_USD": round(t50_s, 2),
            "Top50_Wins_Share_GP_Pct": round(t50_sh, 2),
            "Net_Ex_Top50_USD": round(n_ex50, 2),
            "PF_Ex_Top50": round(pf_ex50, 6),
            "Top1Pct_Wins_Count": k1pct,
            "Top1Pct_Wins_Share_GP_Pct": round(t1p_sh, 2),
            "Net_Ex_Top1Pct_USD": round(n_ex1p, 2),
            "PF_Ex_Top1Pct": round(pf_ex1p, 6),
            "Worst5_Losses_USD": round(w5_loss, 2),
            "Worst5_Losses_Share_GL_Pct": round(100.0 * abs(w5_loss) / abs(gl), 2),
            "Worst10_Losses_USD": round(w10_loss, 2),
            "Worst10_Losses_Share_GL_Pct": round(100.0 * abs(w10_loss) / abs(gl), 2),
            "Positive_Years_Of_13": pos_yrs_all,
            "Positive_Years_2014_2025_Of_12": pos_yrs_ex26,
            "Positive_Months_Pct": round(pos_months_pct, 2),
            "Rolling_12M_Positive_Pct": round(r12_pos_pct, 2),
            "Rolling_24M_Positive_Pct": round(r24_pos_pct, 2),
            "Monthly_Annualized_Return_Vol_Ratio": round(monthly_sharpe_like, 4),
            "LOYO_Positive_Count_Of_13": loyo_pos_cnt,
            "LOYO_Worst_Excluded_Year": worst_loyo_yr,
            "LOYO_Worst_Net_USD": round(worst_loyo_net, 2),
            "LOYO_Best_Excluded_Year": best_loyo_yr,
            "LOYO_Best_Net_USD": round(best_loyo_net, 2),
        })

    df_conc = pd.DataFrame(conc_rows)
    df_loyo = pd.DataFrame(loyo_rows)
    df_conc.to_csv(RES_DIR / "04_profit_concentration_and_stability.csv", index=False)
    df_loyo.to_csv(RES_DIR / "04_loyo_sensitivity.csv", index=False)

    print("\n" + "=" * 110)
    print("[04] TASK 9 — PROFIT CONCENTRATION (EX-TOP 10 / EX-TOP 20 WINS) & STABILITY")
    print("=" * 110)
    cols = [
        "Run", "Net_PnL_Completed_USD", "PF_Completed",
        "Top10_Wins_USD", "Top10_Wins_In_2026_Count", "Net_Ex_Top10_USD", "PF_Ex_Top10",
        "Top20_Wins_USD", "Top20_Wins_In_2026_Count", "Net_Ex_Top20_USD", "PF_Ex_Top20",
        "Gini_Positive_Wins", "Positive_Years_Of_13", "Rolling_24M_Positive_Pct", "LOYO_Positive_Count_Of_13",
    ]
    print(df_conc[cols].to_string(index=False))


def run_task10_statistical_validation(data: Dict[str, pd.DataFrame]) -> None:
    """Task 10: Fisher Exact + Newcombe-Wilson + 10,000 IID Bootstrap + 10,000 Monthly Block Bootstrap."""
    rng = np.random.default_rng(SEED)
    pairs = [
        ("T02", "T00"),
        ("T01", "T00"),
        ("T05", "T00"),
        ("T05", "T02"),
        ("T05", "T01"),
        ("T01", "T02"),
    ]

    # Pre-build monthly block index for each run (152 calendar months: 2014-01 .. 2026-08)
    all_ym = [str(p) for p in pd.period_range("2014-01", "2026-08", freq="M")]
    n_months = len(all_ym)
    ym_to_idx = {ym: i for i, ym in enumerate(all_ym)}

    # Monthly aggregates per run (for fast vectorized paired monthly block bootstrap!)
    # Using the SAME resampled month indices across Run A and Run B naturally preserves shared market-regime correlation!
    m_agg: Dict[str, Dict[str, np.ndarray]] = {}
    for r in RUNS:
        comp = data[r][data[r]["IsCensored"] == 0]
        arr_n = np.zeros(n_months, dtype=float)
        arr_stop = np.zeros(n_months, dtype=float)
        arr_s4 = np.zeros(n_months, dtype=float)
        arr_s5 = np.zeros(n_months, dtype=float)
        arr_net = np.zeros(n_months, dtype=float)
        arr_gp = np.zeros(n_months, dtype=float)
        arr_gl = np.zeros(n_months, dtype=float)
        for ym, grp in comp.groupby("YearMonth"):
            idx = ym_to_idx[ym]
            arr_n[idx] = len(grp)
            arr_stop[idx] = (grp["FinalEvent"] == "STOP").sum()
            arr_s4[idx] = (grp["MaxStep"] >= 4).sum()
            arr_s5[idx] = (grp["MaxStep"] >= 5).sum()
            p = grp["FinalProfit"].to_numpy(dtype=float)
            arr_net[idx] = p.sum()
            arr_gp[idx] = p[p > 0].sum()
            arr_gl[idx] = np.abs(p[p < 0].sum())
        m_agg[r] = {"n": arr_n, "stop": arr_stop, "s4": arr_s4, "s5": arr_s5, "net": arr_net, "gp": arr_gp, "gl": arr_gl}

    # Draw shared monthly block bootstrap indices (N_BOOT x n_months) — paired by calendar month!
    boot_m_idx = rng.integers(0, n_months, size=(N_BOOT, n_months))

    # Pre-compute monthly block bootstrap distributions for each run
    block_boot: Dict[str, Dict[str, np.ndarray]] = {}
    for r in RUNS:
        a = m_agg[r]
        bn = a["n"][boot_m_idx].sum(axis=1)
        bs = a["stop"][boot_m_idx].sum(axis=1)
        b4 = a["s4"][boot_m_idx].sum(axis=1)
        b5 = a["s5"][boot_m_idx].sum(axis=1)
        bnet = a["net"][boot_m_idx].sum(axis=1)
        bgp = a["gp"][boot_m_idx].sum(axis=1)
        bgl = a["gl"][boot_m_idx].sum(axis=1)
        block_boot[r] = {
            "stop_rate": 100.0 * bs / np.maximum(bn, 1.0),
            "s4_rate": 100.0 * b4 / np.maximum(bn, 1.0),
            "s5_rate": 100.0 * b5 / np.maximum(bn, 1.0),
            "exp_usd": bnet / np.maximum(bn, 1.0),
            "net_usd": bnet,
            "pf": bgp / np.maximum(bgl, 1e-9),
        }

    # IID bootstrap distributions per run (trade-level independent resampling, N_BOOT=10,000)
    iid_boot: Dict[str, Dict[str, np.ndarray]] = {}
    single_run_ci: Dict[str, Dict[str, Any]] = {}
    for r in RUNS:
        comp = data[r][data[r]["IsCensored"] == 0]
        n = len(comp)
        st = comp["IsStop"].to_numpy(dtype=np.float64)
        s4 = comp["IsStep4Plus"].to_numpy(dtype=np.float64)
        s5 = comp["IsStep5"].to_numpy(dtype=np.float64)
        pnl = comp["FinalProfit"].to_numpy(dtype=np.float64)
        gp_v = np.where(pnl > 0, pnl, 0.0)
        gl_v = np.where(pnl < 0, -pnl, 0.0)

        # Chunked vectorized sampling so RAM stays tiny
        b_sr = np.empty(N_BOOT)
        b_s4 = np.empty(N_BOOT)
        b_s5 = np.empty(N_BOOT)
        b_exp = np.empty(N_BOOT)
        b_pf = np.empty(N_BOOT)
        chunk = 1000
        for start in range(0, N_BOOT, chunk):
            end = min(N_BOOT, start + chunk)
            idx = rng.integers(0, n, size=(end - start, n))
            b_sr[start:end] = 100.0 * st[idx].mean(axis=1)
            b_s4[start:end] = 100.0 * s4[idx].mean(axis=1)
            b_s5[start:end] = 100.0 * s5[idx].mean(axis=1)
            b_exp[start:end] = pnl[idx].mean(axis=1)
            b_pf[start:end] = gp_v[idx].sum(axis=1) / np.maximum(gl_v[idx].sum(axis=1), 1e-9)

        iid_boot[r] = {"stop_rate": b_sr, "s4_rate": b_s4, "s5_rate": b_s5, "exp_usd": b_exp, "pf": b_pf}

        w_st = wilson_ci(int(st.sum()), n)
        w_s4 = wilson_ci(int(s4.sum()), n)
        w_s5 = wilson_ci(int(s5.sum()), n)
        single_run_ci[r] = {
            "N_Completed": n,
            "Stop_Rate_Pct": round(100.0 * st.mean(), 4),
            "Stop_Rate_Wilson95_Pct": [round(100.0 * w_st[0], 4), round(100.0 * w_st[1], 4)],
            "Step4Plus_Rate_Pct": round(100.0 * s4.mean(), 4),
            "Step4Plus_Wilson95_Pct": [round(100.0 * w_s4[0], 4), round(100.0 * w_s4[1], 4)],
            "Step5_Rate_Pct": round(100.0 * s5.mean(), 4),
            "Step5_Wilson95_Pct": [round(100.0 * w_s5[0], 4), round(100.0 * w_s5[1], 4)],
            "PF_Completed": round(float(gp_v.sum() / gl_v.sum()), 4),
            "PF_IID_Boot95": [round(float(np.percentile(b_pf, 2.5)), 4), round(float(np.percentile(b_pf, 97.5)), 4)],
            "PF_Block_Boot95": [round(float(np.percentile(block_boot[r]["pf"], 2.5)), 4), round(float(np.percentile(block_boot[r]["pf"], 97.5)), 4)],
            "Expectancy_USD": round(float(pnl.mean()), 4),
            "Expectancy_IID_Boot95_USD": [round(float(np.percentile(b_exp, 2.5)), 4), round(float(np.percentile(b_exp, 97.5)), 4)],
            "Expectancy_Block_Boot95_USD": [round(float(np.percentile(block_boot[r]["exp_usd"], 2.5)), 4), round(float(np.percentile(block_boot[r]["exp_usd"], 97.5)), 4)],
        }

    # Build pairwise validation table
    val_rows: List[Dict[str, Any]] = []

    # 1. Rate metrics: Stop_Rate (Completed & Opened), Step4Plus_Rate (Completed & Opened), Step5_Rate (Completed)
    rate_specs = [
        ("Stop_Rate_Completed", "Completed", "IsStop", "stop_rate"),
        ("Stop_Rate_Opened", "Opened", "IsStop", None),
        ("Step4Plus_Rate_Completed", "Completed", "IsStep4Plus", "s4_rate"),
        ("Step4Plus_Rate_Opened", "Opened", "IsStep4Plus", None),
        ("Step5_Rate_Completed", "Completed", "IsStep5", "s5_rate"),
    ]

    for metric_name, denom_type, col_flag, boot_key in rate_specs:
        raw_ps = []
        tmp_rows = []
        for rA, rB in pairs:
            dfA = data[rA] if denom_type == "Opened" else data[rA][data[rA]["IsCensored"] == 0]
            dfB = data[rB] if denom_type == "Opened" else data[rB][data[rB]["IsCensored"] == 0]
            kA, nA = int(dfA[col_flag].sum()), int(len(dfA))
            kB, nB = int(dfB[col_flag].sum()), int(len(dfB))
            pA, pB = 100.0 * kA / nA, 100.0 * kB / nB
            diff_pp = pA - pB
            rrr_pct = 100.0 * (pB - pA) / pB if pB > 0 else 0.0

            # Two-sided Fisher's exact test
            table = [[kA, nA - kA], [kB, nB - kB]]
            odds_r, p_fisher = stats.fisher_exact(table, alternative="two-sided")
            # Newcombe-Wilson 95% CI for diff (in percentage points)
            nw_lo, nw_hi = newcombe_wilson_diff_ci(kA, nA, kB, nB)

            # Bootstrap 95% CIs
            if boot_key is not None:
                d_iid = iid_boot[rA][boot_key] - iid_boot[rB][boot_key]
                d_blk = block_boot[rA][boot_key] - block_boot[rB][boot_key]
                iid_lo, iid_hi = float(np.percentile(d_iid, 2.5)), float(np.percentile(d_iid, 97.5))
                blk_lo, blk_hi = float(np.percentile(d_blk, 2.5)), float(np.percentile(d_blk, 97.5))
                p_boot_iid = float(2.0 * min(np.mean(d_iid <= 0), np.mean(d_iid >= 0)))
                p_boot_blk = float(2.0 * min(np.mean(d_blk <= 0), np.mean(d_blk >= 0)))
            else:
                iid_lo = iid_hi = blk_lo = blk_hi = p_boot_iid = p_boot_blk = float("nan")

            raw_ps.append(float(p_fisher))
            tmp_rows.append({
                "Metric": metric_name,
                "Denominator": denom_type,
                "Run_A": rA,
                "Run_B": rB,
                "Comparison": f"{rA}_vs_{rB}",
                "Events_A": kA,
                "N_A": nA,
                "Value_A": round(pA, 4),
                "Events_B": kB,
                "N_B": nB,
                "Value_B": round(pB, 4),
                "Diff_A_minus_B": round(diff_pp, 4),
                "Relative_Reduction_vs_B_Pct": round(rrr_pct, 2),
                "Odds_Ratio": round(float(odds_r), 4),
                "Fisher_p_TwoSided": float(p_fisher),
                "Newcombe_CI95_Lo": round(100.0 * nw_lo, 4),
                "Newcombe_CI95_Hi": round(100.0 * nw_hi, 4),
                "IID_Boot_CI95_Lo": round(iid_lo, 4) if not math.isnan(iid_lo) else None,
                "IID_Boot_CI95_Hi": round(iid_hi, 4) if not math.isnan(iid_hi) else None,
                "IID_Boot_p_TwoSided": round(p_boot_iid, 6) if not math.isnan(p_boot_iid) else None,
                "MonthlyBlock_Boot_CI95_Lo": round(blk_lo, 4) if not math.isnan(blk_lo) else None,
                "MonthlyBlock_Boot_CI95_Hi": round(blk_hi, 4) if not math.isnan(blk_hi) else None,
                "MonthlyBlock_Boot_p_TwoSided": round(p_boot_blk, 6) if not math.isnan(p_boot_blk) else None,
            })

        p_holm = holm_adjust(raw_ps)
        p_fdr = bh_fdr_adjust(raw_ps)
        for row_i, ph, pfdr in zip(tmp_rows, p_holm, p_fdr):
            row_i["Fisher_p_Holm6"] = round(ph, 6)
            row_i["Fisher_p_BH_FDR6"] = round(pfdr, 6)
            row_i["Sig_Fisher_05"] = bool(row_i["Fisher_p_TwoSided"] < 0.05)
            row_i["Sig_Holm_05"] = bool(ph < 0.05)
            row_i["Sig_BlockBoot_95"] = bool(
                row_i["MonthlyBlock_Boot_CI95_Lo"] is not None
                and (row_i["MonthlyBlock_Boot_CI95_Lo"] > 0 or row_i["MonthlyBlock_Boot_CI95_Hi"] < 0)
            )
            val_rows.append(row_i)

    # 2. Economic metrics: Profit Factor & Expectancy (USD/trade) via IID & Paired Monthly Block Bootstrap
    for metric_name, bkey in [("Profit_Factor_Completed", "pf"), ("Expectancy_USD_Completed", "exp_usd")]:
        raw_ps_blk = []
        tmp_rows = []
        for rA, rB in pairs:
            cA = data[rA][data[rA]["IsCensored"] == 0]["FinalProfit"].to_numpy(dtype=float)
            cB = data[rB][data[rB]["IsCensored"] == 0]["FinalProfit"].to_numpy(dtype=float)
            if bkey == "pf":
                vA = float(cA[cA > 0].sum() / abs(cA[cA < 0].sum()))
                vB = float(cB[cB > 0].sum() / abs(cB[cB < 0].sum()))
            else:
                vA = float(cA.mean())
                vB = float(cB.mean())
            diff_v = vA - vB
            d_iid = iid_boot[rA][bkey] - iid_boot[rB][bkey]
            d_blk = block_boot[rA][bkey] - block_boot[rB][bkey]
            iid_lo, iid_hi = float(np.percentile(d_iid, 2.5)), float(np.percentile(d_iid, 97.5))
            blk_lo, blk_hi = float(np.percentile(d_blk, 2.5)), float(np.percentile(d_blk, 97.5))
            p_iid = float(2.0 * min(np.mean(d_iid <= 0), np.mean(d_iid >= 0)))
            p_blk = float(2.0 * min(np.mean(d_blk <= 0), np.mean(d_blk >= 0)))
            raw_ps_blk.append(p_blk)
            tmp_rows.append({
                "Metric": metric_name,
                "Denominator": "Completed",
                "Run_A": rA,
                "Run_B": rB,
                "Comparison": f"{rA}_vs_{rB}",
                "Events_A": None,
                "N_A": len(cA),
                "Value_A": round(vA, 4),
                "Events_B": None,
                "N_B": len(cB),
                "Value_B": round(vB, 4),
                "Diff_A_minus_B": round(diff_v, 4),
                "Relative_Reduction_vs_B_Pct": None,
                "Odds_Ratio": None,
                "Fisher_p_TwoSided": None,
                "Newcombe_CI95_Lo": None,
                "Newcombe_CI95_Hi": None,
                "IID_Boot_CI95_Lo": round(iid_lo, 4),
                "IID_Boot_CI95_Hi": round(iid_hi, 4),
                "IID_Boot_p_TwoSided": round(p_iid, 6),
                "MonthlyBlock_Boot_CI95_Lo": round(blk_lo, 4),
                "MonthlyBlock_Boot_CI95_Hi": round(blk_hi, 4),
                "MonthlyBlock_Boot_p_TwoSided": round(p_blk, 6),
            })

        p_holm = holm_adjust(raw_ps_blk)
        p_fdr = bh_fdr_adjust(raw_ps_blk)
        for row_i, ph, pfdr in zip(tmp_rows, p_holm, p_fdr):
            row_i["Fisher_p_Holm6"] = round(ph, 6)
            row_i["Fisher_p_BH_FDR6"] = round(pfdr, 6)
            row_i["Sig_Fisher_05"] = None
            row_i["Sig_Holm_05"] = bool(ph < 0.05)
            row_i["Sig_BlockBoot_95"] = bool(row_i["MonthlyBlock_Boot_CI95_Lo"] > 0 or row_i["MonthlyBlock_Boot_CI95_Hi"] < 0)
            val_rows.append(row_i)

    # 3. Also run Paired Exact McNemar on the 7,637 SignalID universe for Stop incidence (accounts for shared signal pairing!)
    mcnemar_summary = {}
    stop_sets = {r: set(data[r].loc[data[r]["IsStop"] == 1, "SignalID"].astype(int)) for r in RUNS}
    for rA, rB in pairs:
        sA, sB = stop_sets[rA], stop_sets[rB]
        b_only_A = len(sA - sB)
        c_only_B = len(sB - sA)
        p_mcn = float(stats.binomtest(b_only_A, b_only_A + c_only_B, 0.5, alternative="two-sided").pvalue) if (b_only_A + c_only_B) > 0 else 1.0
        mcnemar_summary[f"{rA}_vs_{rB}"] = {
            "both_stop": len(sA & sB),
            f"{rA}_only_stop": b_only_A,
            f"{rB}_only_stop": c_only_B,
            "mcnemar_exact_p": round(p_mcn, 8),
        }

    df_val = pd.DataFrame(val_rows)
    df_val.to_csv(OUT_DIR / "FAM_Phase_5_1_Statistical_Validation.csv", index=False)
    (RES_DIR / "04_statistical_validation_detail.json").write_text(
        json.dumps(
            {
                "seed": SEED,
                "n_bootstrap": N_BOOT,
                "calendar_months_in_block_bootstrap": n_months,
                "single_run_95pct_cis": single_run_ci,
                "paired_mcnemar_signal_universe_7637": mcnemar_summary,
            },
            indent=2,
        ),
        encoding="utf-8",
    )

    print("\n" + "=" * 110)
    print("[04] TASK 10 — STATISTICAL VALIDATION (FISHER EXACT + 10k IID & MONTHLY BLOCK BOOTSTRAP)")
    print("=" * 110)
    v_show = df_val[df_val["Metric"].isin(["Stop_Rate_Completed", "Step4Plus_Rate_Completed", "Profit_Factor_Completed", "Expectancy_USD_Completed"])]
    print(v_show[["Metric", "Comparison", "Value_A", "Value_B", "Diff_A_minus_B", "Fisher_p_TwoSided", "Fisher_p_Holm6", "IID_Boot_CI95_Lo", "IID_Boot_CI95_Hi", "MonthlyBlock_Boot_CI95_Lo", "MonthlyBlock_Boot_CI95_Hi", "Sig_BlockBoot_95"]].to_string(index=False))
    print("\nSingle-Run 95% CIs:")
    print(json.dumps(single_run_ci, indent=2))
    print("\nPaired McNemar (7,637 signal universe — STOP incidence):")
    print(json.dumps(mcnemar_summary, indent=2))


def run_task12_sensitivity(data: Dict[str, pd.DataFrame]) -> None:
    """Task 12: Sensitivity by Direction (BUY/SELL), ATR Regime (Fixed T00 Quartiles + RX Regime), and Gann Status."""
    # Fixed ATR quartile cutpoints from T00 Completed (uniform across all 4 runs!)
    t00_atr = data["T00"].loc[data["T00"]["IsCensored"] == 0, "ATR_M1"].astype(float)
    q25, q50, q75 = [float(t00_atr.quantile(q)) for q in (0.25, 0.50, 0.75)]
    print(f"\n[04] Task 12 — Fixed T00 ATR_M1 Quartile Cutpoints: Q25={q25:.4f}, Q50={q50:.4f}, Q75={q75:.4f}")

    def atr_bin(s: pd.Series) -> pd.Series:
        return pd.cut(
            s.astype(float),
            bins=[-1e9, q25, q50, q75, 1e9],
            labels=[
                f"Q1_Low (<={q25:.3f})",
                f"Q2_MidLow ({q25:.3f}-{q50:.3f}]",
                f"Q3_MidHigh ({q50:.3f}-{q75:.3f}]",
                f"Q4_High (>{q75:.3f})",
            ],
        ).astype(str)

    sens_rows: List[Dict[str, Any]] = []

    def eval_group(dim: str, level: str, r: str, sub: pd.DataFrame) -> Dict[str, Any]:
        n = int(len(sub))
        tp = int((sub["FinalEvent"] == "TP").sum())
        st = int((sub["FinalEvent"] == "STOP").sum())
        s4 = int((sub["MaxStep"] >= 4).sum())
        s5 = int((sub["MaxStep"] >= 5).sum())
        pnl = sub["FinalProfit"].astype(float)
        gp = float(pnl[pnl > 0].sum())
        gl = float(pnl[pnl < 0].sum())
        net = float(pnl.sum())
        pf = (gp / abs(gl)) if gl < 0 else (float("inf") if gp > 0 else 0.0)
        avg_tp = float(sub.loc[sub["FinalEvent"] == "TP", "FinalProfit"].mean()) if tp else 0.0
        return {
            "Dimension": dim,
            "Stratum": level,
            "Run": r,
            "Completed_N": n,
            "TP": tp,
            "STOP": st,
            "Stop_Rate_Pct": round(100.0 * st / n, 4) if n else 0.0,
            "Step4Plus_Rate_Pct": round(100.0 * s4 / n, 4) if n else 0.0,
            "Step5_Rate_Pct": round(100.0 * s5 / n, 4) if n else 0.0,
            "Gross_Profit_USD": round(gp, 2),
            "Gross_Loss_USD": round(gl, 2),
            "Net_PnL_USD": round(net, 2),
            "PF": round(pf, 4) if math.isfinite(pf) else None,
            "Avg_TP_USD": round(avg_tp, 4),
            "Avg_ATR_M1": round(float(sub["ATR_M1"].mean()), 4) if n else 0.0,
        }

    for r in RUNS:
        comp = data[r][data[r]["IsCensored"] == 0].copy()
        comp["ATR_Quartile_T00"] = atr_bin(comp["ATR_M1"])
        comp["ATR_Regime_Band"] = pd.cut(
            comp["M1_ATRRegime"].astype(float),
            bins=[-1e9, 0.85, 1.15, 1e9],
            labels=["Compressed (<0.85)", "Normal (0.85-1.15]", "Expanded (>1.15)"],
        ).astype(str)
        comp["Gann_Status"] = np.where(comp["GannAligned"] == 1, "GannAligned_1", "GannCounter_0")
        comp["Gann_x_Dir"] = comp["Gann_Status"] + "_" + comp["Direction"].astype(str)
        comp["CounterEMA_Label"] = np.where(comp["CounterEMA200"] == 1, "CounterEMA200_1", "WithEMA200_0")
        comp["RoomH4_Bin"] = np.where(
            comp["RoomAgainstATR_H4"].isna(),
            "RoomH4_NA",
            np.where(comp["RoomAgainstATR_H4"] >= 1.5, "RoomH4_High (>=1.5)", "RoomH4_Low (<1.5)"),
        )

        for dim, col in [
            ("Direction", "Direction"),
            ("ATR_Quartile_FixedT00", "ATR_Quartile_T00"),
            ("RX_M1_ATRRegime_Band", "ATR_Regime_Band"),
            ("Gann_Status", "Gann_Status"),
            ("Gann_x_Direction", "Gann_x_Dir"),
            ("CounterEMA200", "CounterEMA_Label"),
            ("RoomAgainstATR_H4_Split", "RoomH4_Bin"),
        ]:
            for lvl, grp in comp.groupby(col, sort=True):
                sens_rows.append(eval_group(dim, str(lvl), r, grp))

    df_sens = pd.DataFrame(sens_rows)
    df_sens.to_csv(RES_DIR / "04_sensitivity_direction_atr_gann.csv", index=False)

    print("\n" + "=" * 110)
    print("[04] TASK 12 — SENSITIVITY SUMMARY (DIRECTION, ATR QUARTILE, GANN STATUS)")
    print("=" * 110)
    for dim in ["Direction", "ATR_Quartile_FixedT00", "Gann_Status"]:
        print(f"\n--- {dim} ---")
        sub = df_sens[df_sens["Dimension"] == dim]
        print(sub[["Stratum", "Run", "Completed_N", "STOP", "Stop_Rate_Pct", "Step4Plus_Rate_Pct", "Net_PnL_USD", "PF", "Avg_TP_USD"]].to_string(index=False))


def main() -> None:
    data = {r: load_enriched_run(r) for r in RUNS}
    run_task7_feature_audit(data)
    run_task9_concentration_and_stability(data)
    run_task10_statistical_validation(data)
    run_task12_sensitivity(data)
    print("\n[04] DONE.")


if __name__ == "__main__":
    main()
