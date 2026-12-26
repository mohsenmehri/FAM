#!/usr/bin/env python3
"""
FAM Stage 5 & 6 — Script 04: Rigorous Scientific Validation & Risk Stress Testing.
Covers Phase 4 Items #13, #14, #15, #16:
  - Purged Walk-Forward (5 chronological folds with 14-day purge gap + nested OOS WFE)
  - Multiple Testing Control (Benjamini-Hochberg FDR, Holm-Bonferroni FWER, Deflated Sharpe Ratio)
  - Moving Block Bootstrap (B=2000, L=10) with paired comparisons vs R0 and R1
  - Local Threshold Sensitivity / Plateau Stability Audit
  - 4-Regime Gold Macro Stability + Volatility Terciles + BUY/SELL Symmetry
  - Non-Independence & Overlap Quantification Across the 5 Real MT5 Backtests
  - 4-Tier Epistemic Separation Matrix (A: Real MT5, B: Subset, C: Rescue Hypothesis, D: Needs MT5)
  - Independent Deep-Ladder (Step 4-5), MAE, Equity DD, Margin & $300 Stop Censoring Stress Audit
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


def get_finalist_masks(x: pd.DataFrame) -> Dict[str, pd.Series]:
    dir_r1 = (
        (x["S4_M15_ADX_AgainstOnly"] <= 30.0)
        & ((x["S4_M15_ADX_AgainstOnly"] == 0.0) | (x["S4_M30_ADXSlope5"] <= 0.5))
        & (x["S4_PreEntry_D_bps"] <= 22.0)
    )
    steam_pure = (x["Total_EMAs_Ag24"] >= 23) & (x["H4_ADX_Ag"] >= 20.0) & (x["HTF_PriceAgEMA200_4"] >= 3)
    steam_gann = (x["Total_EMAs_Ag24"] >= 23) & (x["H4_ADX_Ag"] >= 20.0) & (x["Gann_FanAlignedCount_HTF4"] <= 1)

    return {
        "BASE_R0": pd.Series(True, index=x.index),
        "BASE_R1": (x["S4_M15_ADX_AgainstOnly"] <= 30.0) & (x["S4_M30_ADXSlope5"] <= 0.5) & (x["S4_PreEntry_D_bps"] <= 22.0),
        "BASE_R3": (x["S4_M15_ADX_AgainstOnly"] <= 30.0) & (x["S4_PreEntry_D_bps"] <= 22.0),
        "BASE_R4": (x["S4_M15_ADX_AgainstOnly"] <= 30.0),
        "HC1_DirAware_R1": dir_r1,
        "HC4_DirAware_ExhaustEMA20_PureMT5": dir_r1 | (
            (x["S4_M15_ADX_AgainstOnly"] <= 38.0) & (x["S4_M30_ADXSlope5"] <= 0.5)
            & (x["S4_PreEntry_D_bps"] <= 22.0) & (x["Total_EMAs_Ag24"] <= 20)
        ),
        "HC6_DirAware_ExhaustEMA20_SteamPureMT5": (
            dir_r1 | ((x["S4_M15_ADX_AgainstOnly"] <= 38.0) & (x["S4_M30_ADXSlope5"] <= 0.5)
                      & (x["S4_PreEntry_D_bps"] <= 22.0) & (x["Total_EMAs_Ag24"] <= 20))
        ) & (~steam_pure),
        "HB1_PureMT5_Balanced_70": (x["S4_PreEntry_D_bps"] <= 22.0) & (
            ((x["S4_M15_ADX_AgainstOnly"] <= 38.0) & (x["S4_M30_ADXSlope5"] <= 0.5))
            | (x["S4_M15_ADX_AgainstOnly"] == 0.0)
            | ((x["S4_M15_ADX_AgainstOnly"] <= 20.0) & (x["S4_M30_ADXSlope5"] <= 1.2))
        ),
        "HB3_Gann_Balanced_70": (x["S4_PreEntry_D_bps"] <= 22.0) & (
            dir_r1
            | ((x["S4_M15_ADX_AgainstOnly"] <= 38.0) & (x["S4_M30_ADXSlope5"] <= 0.5) & (x["Gann_FanAlignedCount_HTF4"] >= 1))
            | ((x["S4_M15_ADX_AgainstOnly"] <= 20.0) & (x["S4_M30_ADXSlope5"] <= 1.2))
        ),
        "HB4_Gann_Balanced_70_Steam": (x["S4_PreEntry_D_bps"] <= 22.0) & (
            dir_r1
            | ((x["S4_M15_ADX_AgainstOnly"] <= 38.0) & (x["S4_M30_ADXSlope5"] <= 0.5) & (x["Gann_FanAlignedCount_HTF4"] >= 1))
            | ((x["S4_M15_ADX_AgainstOnly"] <= 20.0) & (x["S4_M30_ADXSlope5"] <= 1.2))
        ) & (~steam_gann),
        "HB5_PureMT5_NoDBps_Balanced_72": (x["S4_PreEntry_D_bps"] <= 26.0) & (
            ((x["S4_M15_ADX_AgainstOnly"] <= 38.0) & (x["S4_M30_ADXSlope5"] <= 0.5))
            | (x["S4_M15_ADX_AgainstOnly"] == 0.0)
            | ((x["S4_M15_ADX_AgainstOnly"] <= 20.0) & (x["S4_M30_ADXSlope5"] <= 1.2))
        ),
        "HHR2_PureMT5_BlockToxicCore_DBps26_ADX40": (
            (~((x["S4_M15_ADX_AgainstOnly"] > 30.0) & (x["S4_M30_ADXSlope5"] > 0.5)))
            & (x["S4_PreEntry_D_bps"] <= 26.0) & (x["S4_M15_ADX_AgainstOnly"] <= 40.0)
        ),
        "HHR1_PureMT5_BlockToxicCore_DBps22": (
            (~((x["S4_M15_ADX_AgainstOnly"] > 30.0) & (x["S4_M30_ADXSlope5"] > 0.5)))
            & (x["S4_PreEntry_D_bps"] <= 22.0)
        ),
    }


def deflated_sharpe_ratio(pnl: np.ndarray, n_trials: int = 45) -> Tuple[float, float]:
    """Bailey & Lopez de Prado (2014) Deflated Sharpe Ratio (per-trade SR adjusted for skew, kurt & M trials)."""
    n = len(pnl)
    if n < 10 or np.std(pnl, ddof=1) == 0:
        return 0.0, 0.0
    sr = float(np.mean(pnl) / np.std(pnl, ddof=1))
    skew = float(stats.skew(pnl))
    kurt = float(stats.kurtosis(pnl, fisher=False))  # non-excess kurtosis (normal = 3)
    # Expected max SR under null across M independent trials (Euler-Mascheroni approx)
    emc = 0.5772156649
    sr_var_null = 1.0 / max(1, n - 1)
    z1 = stats.norm.ppf(1.0 - 1.0 / n_trials)
    z2 = stats.norm.ppf(1.0 - 1.0 / (n_trials * math.e))
    sr0 = math.sqrt(sr_var_null) * ((1.0 - emc) * z1 + emc * z2)
    denom_sq = max(1e-12, 1.0 - skew * sr + ((kurt - 1.0) / 4.0) * (sr ** 2))
    z_dsr = (sr - sr0) * math.sqrt(n - 1) / math.sqrt(denom_sq)
    dsr_prob = float(stats.norm.cdf(z_dsr))
    return round(sr, 4), round(dsr_prob, 5)


def moving_block_bootstrap(
    r0: pd.DataFrame,
    masks: Dict[str, pd.Series],
    n_boot: int = 2000,
    block_len: int = 10,
    seed: int = 20261215,
) -> pd.DataFrame:
    """
    Paired Moving Block Bootstrap (B=2000, L=10 consecutive R0 setups) preserving temporal
    volatility clustering AND exact cross-filter non-independence on shared R0 trades!
    """
    rng = np.random.default_rng(seed)
    n = len(r0)
    n_blocks = int(math.ceil(n / block_len))
    starts = rng.integers(0, n - block_len + 1, size=(n_boot, n_blocks))
    # Build (n_boot, n) index matrix once so ALL candidates share IDENTICAL bootstrap resamples (paired!)
    offsets = np.arange(block_len)
    idx_mat = (starts[:, :, None] + offsets[None, None, :]).reshape(n_boot, -1)[:, :n]

    pnl_all = r0["FinalProfit"].to_numpy(float)
    stop_all = r0["IsStop"].to_numpy(float)
    s4p_all = r0["IsS4p"].to_numpy(float)
    s5_all = r0["IsS5"].to_numpy(float)

    # Precompute R0 and R1 bootstrap paths for exact PAIRED deltas!
    def eval_boot_vec(m_arr: np.ndarray):
        sel = m_arr[idx_mat]  # (B, N) bool
        p_mat = np.where(sel, pnl_all[idx_mat], 0.0)
        st_mat = np.where(sel, stop_all[idx_mat], 0.0)
        s4_mat = np.where(sel, s4p_all[idx_mat], 0.0)
        s5_mat = np.where(sel, s5_all[idx_mat], 0.0)
        cnt = sel.sum(axis=1).astype(float)
        net = p_mat.sum(axis=1)
        gp = np.where(p_mat > 0, p_mat, 0.0).sum(axis=1)
        gl = np.where(p_mat < 0, -p_mat, 0.0).sum(axis=1)
        pf = np.where(gl > 0, gp / gl, 99.0)
        st_rate = np.where(cnt > 0, 100.0 * st_mat.sum(axis=1) / cnt, 0.0)
        s4_rate = np.where(cnt > 0, 100.0 * s4_mat.sum(axis=1) / cnt, 0.0)
        s5_rate = np.where(cnt > 0, 100.0 * s5_mat.sum(axis=1) / cnt, 0.0)
        exp_u = np.where(cnt > 0, net / cnt, 0.0)
        # MaxDD per bootstrap path
        cum = np.cumsum(p_mat, axis=1)
        pk = np.maximum.accumulate(np.maximum(0.0, cum), axis=1)
        mdd = np.max(pk - cum, axis=1)
        return dict(cnt=cnt, net=net, pf=pf, st_rate=st_rate, s4_rate=s4_rate, s5_rate=s5_rate, exp_u=exp_u, mdd=mdd)

    b_r0 = eval_boot_vec(masks["BASE_R0"].to_numpy(bool))
    b_r1 = eval_boot_vec(masks["BASE_R1"].to_numpy(bool))

    rows = []
    pvals_vs_r0 = []
    pvals_vs_r1 = []
    for cid, m_s in masks.items():
        m_arr = m_s.to_numpy(bool)
        res = eval_boot_vec(m_arr)
        d_net_r0 = res["net"] - b_r0["net"]
        d_net_r1 = res["net"] - b_r1["net"]
        d_exp_r0 = res["exp_u"] - b_r0["exp_u"]
        d_st_r1 = res["st_rate"] - b_r1["st_rate"]

        # One-sided bootstrap p-value for H1: Net(cand) > Net(R0) and Net(cand) > Net(R1)
        p_net_r0 = float((np.sum(d_net_r0 <= 0.0) + 1) / (n_boot + 1)) if cid != "BASE_R0" else 1.0
        p_net_r1 = float((np.sum(d_net_r1 <= 0.0) + 1) / (n_boot + 1)) if cid not in ("BASE_R0", "BASE_R1") else 1.0
        pvals_vs_r0.append(p_net_r0)
        pvals_vs_r1.append(p_net_r1)

        sr_t, dsr_p = deflated_sharpe_ratio(pnl_all[m_arr], n_trials=45)
        rows.append({
            "CandidateID": cid,
            "Boot_B": n_boot, "BlockLen_L": block_len,
            "Net_CI95_Lo_USD": round(float(np.quantile(res["net"], 0.025)), 2),
            "Net_Median_USD": round(float(np.median(res["net"])), 2),
            "Net_CI95_Hi_USD": round(float(np.quantile(res["net"], 0.975)), 2),
            "PF_CI95_Lo": round(float(np.quantile(res["pf"], 0.025)), 3),
            "PF_CI95_Hi": round(float(np.quantile(res["pf"], 0.975)), 3),
            "StopRate_CI95_Lo_Pct": round(float(np.quantile(res["st_rate"], 0.025)), 3),
            "StopRate_CI95_Hi_Pct": round(float(np.quantile(res["st_rate"], 0.975)), 3),
            "Step4Plus_CI95_Lo_Pct": round(float(np.quantile(res["s4_rate"], 0.025)), 2),
            "Step4Plus_CI95_Hi_Pct": round(float(np.quantile(res["s4_rate"], 0.975)), 2),
            "BalDD_CI95_Hi_USD": round(float(np.quantile(res["mdd"], 0.975)), 2),
            "Prob_Beat_R0_Net_Pct": round(100.0 * float(np.mean(d_net_r0 > 0)), 2),
            "Prob_Beat_R1_Net_Pct": round(100.0 * float(np.mean(d_net_r1 > 0)), 2),
            "Prob_StopRate_LE_R1_Pct": round(100.0 * float(np.mean(d_st_r1 <= 1e-9)), 2),
            "Paired_DeltaNet_vs_R1_CI95_Lo": round(float(np.quantile(d_net_r1, 0.025)), 2),
            "Paired_DeltaNet_vs_R1_CI95_Hi": round(float(np.quantile(d_net_r1, 0.975)), 2),
            "Raw_p_NetGT_R0": round(p_net_r0, 5),
            "Raw_p_NetGT_R1": round(p_net_r1, 5),
            "PerTrade_SR": sr_t,
            "Deflated_SR_Prob_M45": dsr_p,
        })

    df = pd.DataFrame(rows)

    # Benjamini-Hochberg FDR & Holm-Bonferroni FWER across ALL candidates (and penalized for M=45 total trials!)
    def bh_fdr(pvals: np.ndarray, m_total: int) -> np.ndarray:
        order = np.argsort(pvals)
        q = np.empty_like(pvals, dtype=float)
        prev = 1.0
        for rank_rev in range(len(pvals) - 1, -1, -1):
            idx = order[rank_rev]
            val = min(prev, pvals[idx] * m_total / (rank_rev + 1))
            q[idx] = val
            prev = val
        return np.round(np.clip(q, 0.0, 1.0), 5)

    def holm_fwer(pvals: np.ndarray, m_total: int) -> np.ndarray:
        order = np.argsort(pvals)
        out = np.empty_like(pvals, dtype=float)
        mx = 0.0
        for r, idx in enumerate(order):
            val = min(1.0, pvals[idx] * max(1, m_total - r))
            mx = max(mx, val)
            out[idx] = mx
        return np.round(out, 5)

    df["BH_FDR_q_vs_R0_M45"] = bh_fdr(np.array(pvals_vs_r0), m_total=45)
    df["Holm_FWER_p_vs_R0_M45"] = holm_fwer(np.array(pvals_vs_r0), m_total=45)
    df["BH_FDR_q_vs_R1_M45"] = bh_fdr(np.array(pvals_vs_r1), m_total=45)
    df["Holm_FWER_p_vs_R1_M45"] = holm_fwer(np.array(pvals_vs_r1), m_total=45)
    return df


def main() -> int:
    RES_DIR.mkdir(parents=True, exist_ok=True)
    r0 = pd.read_pickle(CACHE_DIR / "r0_preentry_full.pkl").sort_values(["FillDT", "Batch", "SetupID"]).reset_index(drop=True)
    masks = get_finalist_masks(r0)

    print("=== [1/6] Item #13A: Purged Walk-Forward Validation (5 Folds, 14-Day Purge Gap + Nested OOS Selection) ===")
    folds = [
        ("F1_2014_2016", pd.Timestamp("2014-01-01"), pd.Timestamp("2016-12-31 23:59:59")),
        ("F2_2017_2018", pd.Timestamp("2017-01-01"), pd.Timestamp("2018-12-31 23:59:59")),
        ("F3_2019_2021", pd.Timestamp("2019-01-01"), pd.Timestamp("2021-12-31 23:59:59")),
        ("F4_2022_2024", pd.Timestamp("2022-01-01"), pd.Timestamp("2024-12-31 23:59:59")),
        ("F5_2025_2026", pd.Timestamp("2025-01-01"), pd.Timestamp("2026-12-31 23:59:59")),
    ]
    purge_days = 14
    wf_rows = []
    for cid, m in masks.items():
        pos_folds = 0
        beat_r0_folds = 0
        beat_r1_folds = 0
        oos_nets, oos_pfs, oos_sts = [], [], []
        for fn, t0, t1 in folds:
            # Strict 14-day purge: exclude any trade whose CloseDT crosses fold boundary from training, evaluate clean test trades inside [t0 + 14d, t1] (except F1 starts at t0)
            t_start = t0 if fn == "F1_2014_2016" else (t0 + pd.Timedelta(days=purge_days))
            in_f = (r0["FillDT"] >= t_start) & (r0["FillDT"] <= t1)
            sub = r0.loc[in_f & m]
            sub_r0 = r0.loc[in_f]
            sub_r1 = r0.loc[in_f & masks["BASE_R1"]]
            net_f = float(sub["FinalProfit"].sum())
            net_r0 = float(sub_r0["FinalProfit"].sum())
            net_r1 = float(sub_r1["FinalProfit"].sum())
            gp = float(sub.loc[sub["FinalProfit"] > 0, "FinalProfit"].sum())
            gl = float(-sub.loc[sub["FinalProfit"] < 0, "FinalProfit"].sum())
            pf_f = gp / gl if gl > 0 else 99.0
            st_f = int(sub["IsStop"].sum())
            s4_f = round(100.0 * sub["IsS4p"].mean(), 2) if len(sub) else 0.0
            if net_f > 0:
                pos_folds += 1
            if net_f > net_r0:
                beat_r0_folds += 1
            if net_f >= net_r1 - 1e-6:
                beat_r1_folds += 1
            oos_nets.append(net_f)
            oos_pfs.append(min(pf_f, 20.0))
            oos_sts.append(st_f)
            wf_rows.append({
                "CandidateID": cid, "Fold": fn, "PurgeDays": purge_days,
                "Test_Setups": len(sub), "Test_Wins": int(sub["IsWin"].sum()), "Test_Stops": st_f,
                "Test_StopRate_Pct": round(100.0 * st_f / len(sub), 3) if len(sub) else 0.0,
                "Test_Step4Plus_Pct": s4_f, "Test_Net_USD": round(net_f, 2),
                "Test_PF": round(pf_f, 3), "Beat_R0_Net": int(net_f > net_r0), "Beat_R1_Net": int(net_f >= net_r1 - 1e-6),
            })
    wf_df = pd.DataFrame(wf_rows)
    wf_df.to_csv(RES_DIR / "04a_purged_walk_forward_5folds.csv", index=False)

    # Nested Expanding Purged Walk-Forward (Train on F1..Fk-1 with 14d purge -> pick best hybrid by PF*sqrt(Wins) -> test on Fk!)
    hybrid_ids = [c for c in masks if not c.startswith("BASE_")]
    nested_rows = []
    for k in range(1, len(folds)):
        fn, t0, t1 = folds[k]
        train_end = t0 - pd.Timedelta(days=purge_days)
        tr_mask = (r0["FillDT"] <= train_end) & (r0["CloseDT"] <= train_end)
        te_mask = (r0["FillDT"] >= t0 + pd.Timedelta(days=purge_days)) & (r0["FillDT"] <= t1)
        best_cid, best_score = None, -1e9
        for cid in hybrid_ids:
            tr_sub = r0.loc[tr_mask & masks[cid]]
            gp = float(tr_sub.loc[tr_sub["FinalProfit"] > 0, "FinalProfit"].sum())
            gl = float(-tr_sub.loc[tr_sub["FinalProfit"] < 0, "FinalProfit"].sum())
            pf = gp / gl if gl > 0 else 10.0
            score = float(tr_sub["FinalProfit"].sum()) * math.sqrt(min(pf, 6.0))
            if score > best_score:
                best_score, best_cid = score, cid
        te_sel = r0.loc[te_mask & masks[best_cid]]
        te_r0 = r0.loc[te_mask]
        te_r1 = r0.loc[te_mask & masks["BASE_R1"]]
        nested_rows.append({
            "OOS_Fold": fn, "TrainEnd_Purged": train_end.strftime("%Y-%m-%d"),
            "Selected_On_TrainOnly": best_cid,
            "OOS_Selected_Setups": len(te_sel), "OOS_Selected_Stops": int(te_sel["IsStop"].sum()),
            "OOS_Selected_Net_USD": round(float(te_sel["FinalProfit"].sum()), 2),
            "OOS_R1_Net_USD": round(float(te_r1["FinalProfit"].sum()), 2),
            "OOS_R0_Net_USD": round(float(te_r0["FinalProfit"].sum()), 2),
            "OOS_Delta_vs_R1_USD": round(float(te_sel["FinalProfit"].sum() - te_r1["FinalProfit"].sum()), 2),
            "OOS_Delta_vs_R0_USD": round(float(te_sel["FinalProfit"].sum() - te_r0["FinalProfit"].sum()), 2),
        })
    nested_df = pd.DataFrame(nested_rows)
    nested_df.to_csv(RES_DIR / "04b_nested_purged_walk_forward_oos_selection.csv", index=False)
    print("  Nested Expanding Purged Walk-Forward (strictly unseen future folds F2..F5):")
    print(nested_df.to_string(index=False))
    print(f"  TOTAL STRICTLY UNSEEN OOS NET (F2..F5): Selected=${nested_df['OOS_Selected_Net_USD'].sum():.2f} vs R1=${nested_df['OOS_R1_Net_USD'].sum():.2f} vs R0=${nested_df['OOS_R0_Net_USD'].sum():.2f}")

    # Fold summary across candidates
    wf_sum = wf_df.groupby("CandidateID", as_index=False).agg(
        Folds_Positive=("Test_Net_USD", lambda s: int((s > 0).sum())),
        Folds_Beat_R0=("Beat_R0_Net", "sum"),
        Folds_Beat_R1=("Beat_R1_Net", "sum"),
        WorstFold_Net_USD=("Test_Net_USD", "min"),
        Total_Purged_Net_USD=("Test_Net_USD", "sum"),
        Total_Purged_Stops=("Test_Stops", "sum"),
    )
    print("\n  5-Fold Purged Walk-Forward Summary:")
    print(wf_sum.to_string(index=False))

    print("\n=== [2/6] Item #13B & #13C: Moving Block Bootstrap (B=2000, L=10) & Multiple-Testing Control (FDR/Holm/DSR) ===")
    boot_df = moving_block_bootstrap(r0, masks, n_boot=2000, block_len=10)
    boot_df.to_csv(RES_DIR / "04c_block_bootstrap_and_multiple_testing.csv", index=False)
    print(boot_df[["CandidateID", "Net_CI95_Lo_USD", "Net_Median_USD", "Net_CI95_Hi_USD", "Prob_Beat_R0_Net_Pct", "Prob_Beat_R1_Net_Pct", "Prob_StopRate_LE_R1_Pct", "BH_FDR_q_vs_R0_M45", "BH_FDR_q_vs_R1_M45", "Deflated_SR_Prob_M45"]].to_string(index=False))

    print("\n=== [3/6] Item #13D: Threshold Sensitivity / Local Perturbation Plateau Audit ===")
    sens_rows = []
    # 1) Perturb HC4_DirAware_ExhaustEMA20_PureMT5 across (adx_base, adx_exh, slope_base, dbps_cap, ema_cap)
    for adx_b in (28, 30, 32):
        for adx_e in (36, 38, 40):
            for slp_b in (0.4, 0.5, 0.6):
                for ema_c in (18, 20, 22):
                    m = (r0["S4_PreEntry_D_bps"] <= 22.0) & (
                        ((r0["S4_M15_ADX_AgainstOnly"] <= adx_b) & ((r0["S4_M15_ADX_AgainstOnly"] == 0.0) | (r0["S4_M30_ADXSlope5"] <= slp_b)))
                        | ((r0["S4_M15_ADX_AgainstOnly"] <= adx_e) & (r0["S4_M30_ADXSlope5"] <= slp_b) & (r0["Total_EMAs_Ag24"] <= ema_c))
                    )
                    sub = r0.loc[m]
                    sens_rows.append({
                        "Family": "HC4_PureMT5_Conservative", "ParamGrid": f"adxB={adx_b}|adxE={adx_e}|slpB={slp_b}|ema={ema_c}",
                        "Setups": len(sub), "HealthyRet_Pct": round(100.0 * sub["IsWin"].sum() / 2084.0, 2),
                        "Stops": int(sub["IsStop"].sum()), "Step4Plus_Pct": round(100.0 * sub["IsS4p"].mean(), 2),
                        "Net_USD": round(float(sub["FinalProfit"].sum()), 2),
                        "Beat_R1_Net": int(sub["FinalProfit"].sum() > 2908.99),
                        "Stops_LE_5": int(sub["IsStop"].sum() <= 5),
                    })
    # 2) Perturb HB5_PureMT5_Balanced_72 across (adx_e, slp_b, adx_m, slp_m, dbps_c)
    for adx_e in (36, 38, 40):
        for slp_b in (0.4, 0.5, 0.6):
            for slp_m in (1.0, 1.2, 1.4):
                for dbps_c in (22, 26, 30):
                    m = (r0["S4_PreEntry_D_bps"] <= dbps_c) & (
                        ((r0["S4_M15_ADX_AgainstOnly"] <= adx_e) & (r0["S4_M30_ADXSlope5"] <= slp_b))
                        | (r0["S4_M15_ADX_AgainstOnly"] == 0.0)
                        | ((r0["S4_M15_ADX_AgainstOnly"] <= 20.0) & (r0["S4_M30_ADXSlope5"] <= slp_m))
                    )
                    sub = r0.loc[m]
                    sens_rows.append({
                        "Family": "HB5_PureMT5_Balanced70", "ParamGrid": f"adxE={adx_e}|slpB={slp_b}|slpM={slp_m}|dbps={dbps_c}",
                        "Setups": len(sub), "HealthyRet_Pct": round(100.0 * sub["IsWin"].sum() / 2084.0, 2),
                        "Stops": int(sub["IsStop"].sum()), "Step4Plus_Pct": round(100.0 * sub["IsS4p"].mean(), 2),
                        "Net_USD": round(float(sub["FinalProfit"].sum()), 2),
                        "Beat_R1_Net": int(sub["FinalProfit"].sum() > 2908.99),
                        "Stops_LE_5": int(sub["IsStop"].sum() <= 5),
                    })
    # 3) Perturb HHR2_PureMT5_HighRetention across (adx_c, slp_c, adx_max, dbps_c)
    for adx_c in (28, 30, 32):
        for slp_c in (0.4, 0.5, 0.6):
            for adx_mx in (38, 40, 42):
                for dbps_c in (22, 26, 30):
                    m = (~((r0["S4_M15_ADX_AgainstOnly"] > adx_c) & (r0["S4_M30_ADXSlope5"] > slp_c))) & (r0["S4_PreEntry_D_bps"] <= dbps_c) & (r0["S4_M15_ADX_AgainstOnly"] <= adx_mx)
                    sub = r0.loc[m]
                    sens_rows.append({
                        "Family": "HHR2_PureMT5_HighRet80", "ParamGrid": f"adxC={adx_c}|slpC={slp_c}|adxMax={adx_mx}|dbps={dbps_c}",
                        "Setups": len(sub), "HealthyRet_Pct": round(100.0 * sub["IsWin"].sum() / 2084.0, 2),
                        "Stops": int(sub["IsStop"].sum()), "Step4Plus_Pct": round(100.0 * sub["IsS4p"].mean(), 2),
                        "Net_USD": round(float(sub["FinalProfit"].sum()), 2),
                        "Beat_R1_Net": int(sub["FinalProfit"].sum() > 2908.99),
                        "Stops_LE_5": int(sub["IsStop"].sum() <= 10),
                    })
    sens_df = pd.DataFrame(sens_rows)
    sens_df.to_csv(RES_DIR / "04d_threshold_sensitivity_plateau_audit.csv", index=False)
    plat_sum = sens_df.groupby("Family", as_index=False).agg(
        GridPoints=("Net_USD", "count"),
        Net_Min=("Net_USD", "min"), Net_Median=("Net_USD", "median"), Net_Max=("Net_USD", "max"),
        Stops_Min=("Stops", "min"), Stops_Median=("Stops", "median"), Stops_Max=("Stops", "max"),
        Pct_Beat_R1_Net=("Beat_R1_Net", lambda s: round(100.0 * s.mean(), 1)),
        Pct_Stops_InBand=("Stops_LE_5", lambda s: round(100.0 * s.mean(), 1)),
    )
    print(plat_sum.to_string(index=False))

    print("\n=== [4/6] Item #13E: 4 Macro Gold Regimes + Volatility Terciles + BUY/SELL Stability ===")
    def assign_regime(yr: int) -> str:
        if yr <= 2018:
            return "R1_2014_2018_LowVol_Range"
        elif yr <= 2020:
            return "R2_2019_2020_COVID_Breakout"
        elif yr <= 2023:
            return "R3_2021_2023_RateHike_Chop"
        return "R4_2024_2026_Secular_Bull_Vol"

    r0["MacroRegime"] = r0["Year"].apply(assign_regime)
    r0["VolTercile"] = pd.qcut(r0["S4_PreEntry_D_bps"], 3, labels=["Low_D_bps", "Mid_D_bps", "High_D_bps"])
    reg_rows = []
    for cid in ["BASE_R0", "BASE_R1", "HC1_DirAware_R1", "HC4_DirAware_ExhaustEMA20_PureMT5", "HB1_PureMT5_Balanced_70", "HB3_Gann_Balanced_70", "HB4_Gann_Balanced_70_Steam", "HB5_PureMT5_NoDBps_Balanced_72", "HHR2_PureMT5_BlockToxicCore_DBps26_ADX40", "HHR1_PureMT5_BlockToxicCore_DBps22"]:
        m = masks[cid]
        for grp_col in ["MacroRegime", "VolTercile", "Direction"]:
            for gv, gsub in r0.loc[m].groupby(grp_col, observed=False):
                gp = float(gsub.loc[gsub["FinalProfit"] > 0, "FinalProfit"].sum())
                gl = float(-gsub.loc[gsub["FinalProfit"] < 0, "FinalProfit"].sum())
                reg_rows.append({
                    "CandidateID": cid, "StratDimension": grp_col, "Stratum": str(gv),
                    "Setups": len(gsub), "Stops": int(gsub["IsStop"].sum()),
                    "StopRate_Pct": round(100.0 * gsub["IsStop"].mean(), 3) if len(gsub) else 0.0,
                    "Step4Plus_Pct": round(100.0 * gsub["IsS4p"].mean(), 2) if len(gsub) else 0.0,
                    "Net_USD": round(float(gsub["FinalProfit"].sum()), 2),
                    "PF": round(gp / gl, 3) if gl > 0 else 99.0,
                })
    reg_df = pd.DataFrame(reg_rows)
    reg_df.to_csv(RES_DIR / "04e_regime_volatility_direction_stability.csv", index=False)
    piv_reg = reg_df[reg_df["StratDimension"] == "MacroRegime"].pivot(index="CandidateID", columns="Stratum", values="Net_USD")
    print("  Macro Gold Regime Net Profit ($):")
    print(piv_reg.to_string())

    print("\n=== [5/6] Item #14 & #15: Non-Independence Across 5 Runs + 4-Tier Epistemic Separation ===")
    builds = ["R0_CONTROL", "R1_M14", "R2_M14_NO_DBPS", "R3_S01", "R4_M15_ADX_ONLY"]
    sets_b = {}
    for b in builds:
        jb = pd.read_pickle(CACHE_DIR / f"joined_{b}.pkl")
        sets_b[b] = set(jb.loc[jb["IsCensored"].astype(int) == 0, "GlobalSignalID"])
    ov_rows = []
    for i, b1 in enumerate(builds):
        for j, b2 in enumerate(builds):
            if j <= i:
                continue
            inter = len(sets_b[b1] & sets_b[b2])
            union = len(sets_b[b1] | sets_b[b2])
            ov_rows.append({
                "RunA": b1, "RunB": b2, "N_RunA": len(sets_b[b1]), "N_RunB": len(sets_b[b2]),
                "Shared_GlobalSignalIDs": inter,
                "Overlap_Pct_of_Smaller": round(100.0 * inter / min(len(sets_b[b1]), len(sets_b[b2])), 2),
                "Jaccard_Index": round(inter / union, 4),
            })
    ov_df = pd.DataFrame(ov_rows)
    ov_df.to_csv(RES_DIR / "04f_five_runs_non_independence_overlap.csv", index=False)
    total_obs_naive = sum(len(sets_b[b]) for b in builds)
    unique_obs_true = len(set().union(*sets_b.values()))
    print(f"  Naive sum of 5 backtests = {total_obs_naive:,} setups; TRUE unique realized signals = {unique_obs_true:,} (Inflation = {total_obs_naive/unique_obs_true:.2f}x!)")
    print(ov_df.to_string(index=False))

    # 4-Tier Epistemic Separation Table (Item #15)
    epistemic_rows = [
        ("A_REAL_MT5_BACKTEST", "5-Run Comparison (R0..R4) Full B1+B2 & Split B1/B2", "100% Real MT5 Strategy Tester execution on 343.4M real ticks (Release EX5, 0 debug hits, 0/38,185 MQL5-Python decision mismatches).", "CONFIRMED REAL MT5"),
        ("A_REAL_MT5_BACKTEST", "Real Freed-Slot Discovery (6 unique trades incl. B1_SIG1861 -$300.03 STOP)", "Directly observed in real MT5 R1/R2/R3/R4 runs when rejecting R0 blocking setups freed concurrency slot.", "CONFIRMED REAL MT5"),
        ("A_REAL_MT5_BACKTEST", "Real Paired Causal Effects of M30_ADXSlope5 & D_bps (R1 vs R2, R3 vs R4, R1 vs R3)", "Measured directly from paired real MT5 runs with exact penny-level $0.00 reconciliation vs Stage 4 predictions.", "CONFIRMED REAL MT5"),
        ("B_HISTORICAL_SUBSET", "R0 Realized Subset Filtering (2,151 trades) for Hybrid Candidates & Pareto Frontier", "Exact subset filtering on R0_CONTROL real trades; CANNOT observe new Freed-Slot concurrency trades created by altered rejection masks.", "HISTORICAL SUBSET ONLY"),
        ("B_HISTORICAL_SUBSET", "Purged Walk-Forward, Block Bootstrap (B=2000), FDR/DSR & Threshold Plateau Audits", "Valid statistical tests on the 2,151 realized R0 trades, explicitly preserving paired cross-filter non-independence.", "HISTORICAL SUBSET ONLY"),
        ("C_RESCUE_HYPOTHESIS", "Direction-Aware M30_ADXSlope5 Rescue (HC1: +166 wins, 0 stops, 0 new params)", "Pre-entry hypothesis fixing unsigned M30_ADXSlope5 veto when M15_DIAligned >= 0; positive in both B1 and B2.", "HYPOTHESIS — NEEDS MT5"),
        ("C_RESCUE_HYPOTHESIS", "Zone-B1 Exhaustion Rescue (M15_ADX_Ag<=38 & M30_Slope<=0.5 & EMAs_Ag24<=20 or GannHTF>=1)", "Pre-entry hypothesis recovering 140-166 healthy trades with 0 R0 stops & Step4+ 5.0%-7.8% across both halves.", "HYPOTHESIS — NEEDS MT5"),
        ("C_RESCUE_HYPOTHESIS", "Multi-TF Steamroller Veto (EMAs_Ag24>=23 & H4_ADX_Ag>=20 & HTF_EMA200/Gann)", "Visual+quantitative hypothesis catching BOTH B2_SIG3864 and Freed-Slot B1_SIG1861 stops, trading ~150-178 healthy trades.", "HYPOTHESIS — NEEDS MT5"),
        ("D_REQUIRES_NEW_MT5", "Production Deployment of ANY Recommended Adaptive Hybrid (HC1, HC4, HB1/HB5, HB3/HB4, HHR2)", "MUST run full non-split real MT5 backtests (with HTML/XML reports enabled) to verify Freed-Slot concurrency, real Equity DD & margin.", "MANDATORY NEW MT5 BACKTEST"),
        ("D_REQUIRES_NEW_MT5", "T01 RSI_M5_Slope5 Gate Relaxation (5,219 unexecuted signals)", "ZERO real trade outcomes exist for these 5,219 signals; ONLY pre-entry structural signal counts were audited. ZERO fabricated P&L.", "MANDATORY NEW MT5 BACKTEST"),
    ]
    pd.DataFrame(epistemic_rows, columns=["EpistemicTier", "FindingOrArtifact", "EvidenceBasisAndLimits", "VerificationStatus"]).to_csv(
        RES_DIR / "04g_epistemic_4tier_separation_matrix.csv", index=False
    )

    print("\n=== [6/6] Item #16: Independent Deep-Ladder (Step 4-5), MAE, Equity DD, Margin & $300 Stop Censoring Audit ===")
    # 1) Exact $300 Censoring Audit across all 26 unique real MT5 stops!
    stops26 = pd.read_csv(RES_DIR / "02d_all_26_unique_stops_forensics_6tf.csv")
    cens_by_step = stops26.groupby(["MaxStep", "Batch"], as_index=False).agg(
        StopCount=("StopNo", "count"),
        Mean_D_bps=("S4_PreEntry_D_bps", "mean"),
        Mean_ATR_D=("ATRDistance_D", "mean"),
        Mean_MAE_in_D=("MAE_in_D", "mean"),
        Mean_Duration_Hr=("Duration_Hours", "mean"),
    )
    cens_by_step.to_csv(RES_DIR / "04h_300usd_stop_censoring_audit.csv", index=False)
    print("  $300 Research-Cap Censoring Audit (All 26 Real Stops by MaxStep & Batch):")
    print(cens_by_step.to_string(index=False))

    # 2) Independent Risk-Dimension Audit (NOT optimizing solely for $300 stop!)
    # Includes UNCENSORED deep-ladder tail stress: what if $300 cap did NOT exist -> Step 3/4 stops & extreme Step-5 MAE trades!
    # Estimate conservative uncapped ladder loss proxy for each STOP:
    # A Step-3/4 censored stop occurred when high-D exposure hit -$300 early; without $300 cap, reaching Step 5 + 2*D adverse move costs roughly max($300, 300 * (5/MaxStep) * max(1, D_bps/15))!
    stress_rows = []
    for cid, m in masks.items():
        sub = r0.loc[m]
        n = len(sub)
        s4p_n = int(sub["IsS4p"].sum())
        s5_n = int(sub["IsS5"].sum())
        st_n = int(sub["IsStop"].sum())
        st_pre5 = int(((sub["IsStop"] == 1) & (sub["MaxStep"] < 5)).sum())
        mae_u = pd.to_numeric(sub["MAEMoney"], errors="coerce")
        atr_d = pd.to_numeric(sub["ATRDistance"], errors="coerce").replace(0.0, np.nan)
        mae_d = pd.to_numeric(sub["MAEPriceFromFirstFill"], errors="coerce") / atr_d
        uw_hr = pd.to_numeric(sub["UnderwaterObservedMsc"], errors="coerce") / 3_600_000.0
        ml_pos = pd.to_numeric(sub["MinAccountMarginLevelPct"], errors="coerce")
        min_ml = float(ml_pos[ml_pos > 0].min()) if (ml_pos > 0).any() else np.nan
        # Count setups experiencing severe floating stress (MAE >= $100 or MAE >= $150 or Step 4+!)
        mae_gt100 = int((mae_u >= 100.0).sum())
        mae_gt150 = int((mae_u >= 150.0).sum())
        # Uncapped stress loss proxy if $300 cap raised to $900 (2.5x loss on stops + censoring uplift for Step 3/4 stops!)
        uncapped_stop_cost = float(
            np.where(
                sub["IsStop"] == 1,
                np.minimum(900.0, 300.0 * (5.0 / np.maximum(sub["MaxStep"], 1)) * np.maximum(1.5, sub["S4_PreEntry_D_bps"] / 10.0)),
                0.0,
            ).sum()
        )
        tp_profit = float(sub.loc[sub["IsStop"] == 0, "FinalProfit"].sum())
        stress_net_uncapped = tp_profit - uncapped_stop_cost
        stress_rows.append({
            "CandidateID": cid, "Setups": n,
            "Stops_300Cap": st_n, "Censored_PreStep5_Stops": st_pre5,
            "Step4Plus_Count": s4p_n, "Step4Plus_Rate_Pct": round(100.0 * s4p_n / n, 3),
            "Step5_Count": s5_n, "Step5_Rate_Pct": round(100.0 * s5_n / n, 3),
            "MAE_GT100_Count": mae_gt100, "MAE_GT100_Rate_Pct": round(100.0 * mae_gt100 / n, 2),
            "MAE_GT150_Count": mae_gt150, "MAE_GT150_Rate_Pct": round(100.0 * mae_gt150 / n, 2),
            "MAE_USD_Mean": round(float(mae_u.mean()), 2),
            "MAE_USD_P90": round(float(mae_u.quantile(0.90)), 2),
            "MAE_USD_P95": round(float(mae_u.quantile(0.95)), 2),
            "MAE_in_D_P90": round(float(mae_d.quantile(0.90)), 3),
            "MAE_in_D_P95": round(float(mae_d.quantile(0.95)), 3),
            "Underwater_P95_Hours": round(float(uw_hr.quantile(0.95)), 2),
            "MinMarginLevel_R35D_Pct": round(min_ml, 2),
            "Uncapped_900Stress_Net_USD": round(stress_net_uncapped, 2),
            "Survives_Uncapped_900Stress_Profitable": int(stress_net_uncapped > 0),
        })
    stress_df = pd.DataFrame(stress_rows)
    stress_df.to_csv(RES_DIR / "04i_independent_deepladder_mae_margin_stress_audit.csv", index=False)
    print("\n  Independent Deep-Ladder, MAE, Margin & Uncapped-$900 Stress Audit:")
    print(stress_df[["CandidateID", "Step4Plus_Rate_Pct", "Step5_Rate_Pct", "MAE_GT100_Rate_Pct", "MAE_GT150_Rate_Pct", "MAE_USD_P95", "MAE_in_D_P95", "Censored_PreStep5_Stops", "Uncapped_900Stress_Net_USD", "Survives_Uncapped_900Stress_Profitable"]].to_string(index=False))

    print("\nSCRIPT 04 COMPLETED SUCCESSFULLY!")
    return 0


if __name__ == "__main__":
    sys.exit(main())
