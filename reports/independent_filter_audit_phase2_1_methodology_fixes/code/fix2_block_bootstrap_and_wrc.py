#!/usr/bin/env python3
"""Fixes 2, 3 & 4: Moving Block Bootstrap (MBB), Stationary Bootstrap (SB),
Politis-White Optimal Block Length, Block-Length Sensitivity, and Temporally-Dependent
White's Reality Check (Max-Mean, Studentized Max-T, and Hansen SPA).

Generates:
  - 02_temporal_dependence_and_optimal_block.csv
  - 03_bootstrap_block_length_sensitivity.csv
  - 04_whites_reality_check_temporal_sensitivity.csv
"""
from __future__ import annotations

import pathlib
from typing import Dict, List, Tuple

import numpy as np
import pandas as pd
from scipy import stats

from fix_common import SEED, get_named_filter_masks

# Read-only import of Phase 2 pre-registered 49 rules
from mod4_walkforward_stats import build_preregistered_49_rules  # noqa: E402


# ---------------------------------------------------------------------------
# 1. Temporal Dependence Diagnostics & Politis-White (2004) / PPW (2009) L*
# ---------------------------------------------------------------------------
def ljung_box_q(x: np.ndarray, lag: int) -> Tuple[float, float]:
    x = np.asarray(x, dtype=np.float64)
    n = len(x)
    xc = x - x.mean()
    denom = float(np.dot(xc, xc))
    if denom <= 1e-18 or n <= lag + 1:
        return 0.0, 1.0
    q = 0.0
    for k in range(1, lag + 1):
        rk = float(np.dot(xc[:-k], xc[k:]) / denom)
        q += (rk * rk) / (n - k)
    q *= n * (n + 2)
    p = float(stats.chi2.sf(q, df=lag))
    return q, p


def politis_white_optimal_block(x: np.ndarray) -> Tuple[float, float, int]:
    """Automatic optimal block length estimator (Politis & White 2004; Patton, Politis & White 2009).

    Returns (L_star_StationaryBootstrap, L_star_CircularOrMovingBlock, bandwidth_M).
    """
    x = np.asarray(x, dtype=np.float64)
    T = len(x)
    xc = x - x.mean()
    r0 = float(np.dot(xc, xc) / T)
    if r0 <= 1e-18:
        return 1.0, 1.0, 1

    K_N = max(5, int(np.ceil(np.sqrt(np.log10(max(T, 10))))))
    m_max = min(T - 2, int(np.ceil(np.sqrt(T))) + K_N)
    acov = np.array([float(np.dot(xc[: T - k], xc[k:]) / T) for k in range(m_max + 1)], dtype=np.float64)
    acorr = acov / r0
    crit = 2.0 * np.sqrt(np.log10(max(T, 10)) / T)

    m_hat = m_max - K_N
    for m in range(1, max(2, m_max - K_N + 1)):
        if np.all(np.abs(acorr[m : m + K_N]) < crit):
            m_hat = max(1, m - 1)
            break
    M = max(1, min(2 * m_hat, m_max))

    def lam(u: float) -> float:
        au = abs(u)
        if au <= 0.5:
            return 1.0
        if au <= 1.0:
            return 2.0 * (1.0 - au)
        return 0.0

    g0 = acov[0]
    G_hat = 0.0
    for k in range(1, M + 1):
        w = lam(k / M)
        g0 += 2.0 * w * acov[k]
        G_hat += 2.0 * w * k * acov[k]

    g0 = max(g0, 1e-12)
    # Patton, Politis & White (2009) corrected constants: D_SB = 2*g0^2, D_CB = (4/3)*g0^2
    D_sb = 2.0 * (g0 ** 2)
    D_cb = (4.0 / 3.0) * (g0 ** 2)

    cap = float(min(int(np.ceil(3.0 * np.sqrt(T))), T // 3))
    b_sb = ((2.0 * (G_hat ** 2) / D_sb) ** (1.0 / 3.0)) * (T ** (1.0 / 3.0))
    b_cb = ((2.0 * (G_hat ** 2) / D_cb) ** (1.0 / 3.0)) * (T ** (1.0 / 3.0))
    b_sb = float(np.clip(max(1.0, b_sb), 1.0, cap))
    b_cb = float(np.clip(max(1.0, b_cb), 1.0, cap))
    return round(b_sb, 2), round(b_cb, 2), int(M)


# ---------------------------------------------------------------------------
# 2. Dependent Bootstrap Index Generators (IID, MBB, CBB, Stationary Bootstrap)
# ---------------------------------------------------------------------------
def generate_iid_indices(T: int, B: int, rng: np.random.Generator) -> np.ndarray:
    """Phase 2 baseline i.i.d. resampling (L = 1)."""
    return rng.integers(0, T, size=(B, T), dtype=np.int32)


def generate_mbb_indices(T: int, block_len: int, B: int, rng: np.random.Generator) -> np.ndarray:
    """Moving Block Bootstrap (Kunsch 1989; Liu & Singh 1992): overlapping blocks in [0, T-L]."""
    L = max(1, min(int(block_len), T))
    if L == 1:
        return generate_iid_indices(T, B, rng)
    n_blocks = int(np.ceil(T / L))
    starts = rng.integers(0, T - L + 1, size=(B, n_blocks), dtype=np.int32)
    offsets = np.arange(L, dtype=np.int32)[None, None, :]
    idx = (starts[:, :, None] + offsets).reshape(B, n_blocks * L)[:, :T]
    return idx


def generate_cbb_indices(T: int, block_len: int, B: int, rng: np.random.Generator) -> np.ndarray:
    """Circular Block Bootstrap (Politis & Romano 1992): uniform marginal inclusion at edges."""
    L = max(1, min(int(block_len), T))
    if L == 1:
        return generate_iid_indices(T, B, rng)
    n_blocks = int(np.ceil(T / L))
    starts = rng.integers(0, T, size=(B, n_blocks), dtype=np.int32)
    offsets = np.arange(L, dtype=np.int32)[None, None, :]
    idx = ((starts[:, :, None] + offsets) % T).reshape(B, n_blocks * L)[:, :T]
    return idx


def generate_stationary_bootstrap_indices(T: int, mean_block_len: float, B: int, rng: np.random.Generator) -> np.ndarray:
    """Stationary Bootstrap (Politis & Romano 1994; White 2000): geometric block lengths with mean L."""
    if mean_block_len <= 1.0:
        return generate_iid_indices(T, B, rng)
    p_jump = 1.0 / float(mean_block_len)
    idx = np.empty((B, T), dtype=np.int32)
    idx[:, 0] = rng.integers(0, T, size=B, dtype=np.int32)
    # Vectorized Markov transition across time steps t = 1..T-1
    jumps = rng.random((B, T - 1)) < p_jump
    new_starts = rng.integers(0, T, size=(B, T - 1), dtype=np.int32)
    for t in range(1, T):
        j = jumps[:, t - 1]
        idx[:, t] = np.where(j, new_starts[:, t - 1], (idx[:, t - 1] + 1) % T)
    return idx


def newey_west_longrun_se(mat: np.ndarray, lag: int) -> np.ndarray:
    """HAC (Newey-West Bartlett) standard error of the sample mean for each row of mat (K, T)."""
    K, T = mat.shape
    xc = mat - mat.mean(axis=1, keepdims=True)
    # Gamma_0
    lrv = np.sum(xc * xc, axis=1) / T
    L = max(0, min(int(lag), T - 1))
    for h in range(1, L + 1):
        w = 1.0 - h / (L + 1.0)
        cov_h = np.sum(xc[:, :-h] * xc[:, h:], axis=1) / T
        lrv += 2.0 * w * cov_h
    lrv = np.maximum(lrv, 1e-18)
    return np.sqrt(lrv / T)


# ---------------------------------------------------------------------------
# 3. Main Runner for Fixes 2, 3 & 4
# ---------------------------------------------------------------------------
def run_block_bootstrap_and_wrc(df: pd.DataFrame, out_dir: pathlib.Path) -> Tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    masks = get_named_filter_masks(df)
    rules49 = build_preregistered_49_rules(df)

    # Use strict CloseTime calendar months (142 months, Jan 2014 .. Oct 2025)
    # Note: CloseYearMonth and Open YearMonth both span the exact same 142 calendar months.
    all_months = sorted(df["CloseYearMonth"].unique())
    T = len(all_months)
    m_to_i = {m: i for i, m in enumerate(all_months)}

    def mo_sum(mask: pd.Series, col: str) -> np.ndarray:
        v = np.zeros(T, dtype=np.float64)
        sub = df.loc[mask, ["CloseYearMonth", col]]
        if len(sub) == 0:
            return v
        grp = sub.groupby("CloseYearMonth")[col].sum()
        for ym, val in grp.items():
            v[m_to_i[ym]] = float(val)
        return v

    def mo_cnt(mask: pd.Series) -> np.ndarray:
        v = np.zeros(T, dtype=np.float64)
        sub = df.loc[mask, "CloseYearMonth"]
        if len(sub) == 0:
            return v
        grp = sub.value_counts()
        for ym, val in grp.items():
            v[m_to_i[ym]] = float(val)
        return v

    # ------------------------------------------------------------------
    # CSV 02: Temporal Dependence Diagnostics & Politis-White Optimal Block Length
    # ------------------------------------------------------------------
    diag_rows = []
    diag_rules = [
        ("Baseline", masks["Baseline"]),
        ("A0_D_1_3", masks["A0_D_1_3"]),
        ("H_D_and_H1_gt_0", masks["H_D_and_H1_gt_0"]),
        ("H_str_D_and_H1_ge_5", masks["H_str_D_and_H1_ge_5"]),
        ("Phys_H5_Dbps6_D3_H1ge5", masks["Phys_H5_Dbps6_D3_H1ge5"]),
        ("A_D_and_RSI10_or_H1", masks["A_D_and_RSI10_or_H1"]),
        ("B_FilterB_Proposed", masks["B_FilterB_Proposed"]),
    ]
    pw_lengths_sb = []
    pw_lengths_mbb = []

    for rname, rmask in diag_rules:
        s_net = mo_sum(rmask, "NetPnL_True")
        s_abs = np.abs(s_net)
        s_cnt = mo_cnt(rmask)
        s_s4 = mo_sum(rmask, "IsStep4")
        s_st = mo_sum(rmask, "IsStop")
        for s_lbl, arr in [
            ("Monthly_NetUSD", s_net),
            ("Monthly_AbsNetUSD_VolCluster", s_abs),
            ("Monthly_TradeCount_Regime", s_cnt),
            ("Monthly_S4Count", s_s4),
            ("Monthly_StopCount", s_st),
        ]:
            def acf(k: int) -> float:
                if np.std(arr[:-k]) < 1e-12 or np.std(arr[k:]) < 1e-12:
                    return 0.0
                return float(np.corrcoef(arr[:-k], arr[k:])[0, 1])

            q6, p6 = ljung_box_q(arr, 6)
            q12, p12 = ljung_box_q(arr, 12)
            l_sb, l_cb, bw_m = politis_white_optimal_block(arr)
            if s_lbl in ("Monthly_NetUSD", "Monthly_AbsNetUSD_VolCluster", "Monthly_TradeCount_Regime"):
                pw_lengths_sb.append(l_sb)
                pw_lengths_mbb.append(l_cb)
            diag_rows.append({
                "Rule": rname,
                "MonthlySeries": s_lbl,
                "T_Months": T,
                "Mean": round(float(arr.mean()), 3),
                "Std": round(float(arr.std(ddof=1)), 3),
                "ACF_Lag1": round(acf(1), 4),
                "ACF_Lag2": round(acf(2), 4),
                "ACF_Lag3": round(acf(3), 4),
                "ACF_Lag6": round(acf(6), 4),
                "ACF_Lag12": round(acf(12), 4),
                "LjungBox_Q6": round(q6, 3),
                "LjungBox_p6": round(p6, 6),
                "LjungBox_Q12": round(q12, 3),
                "LjungBox_p12": round(p12, 6),
                "PW_Bandwidth_M": bw_m,
                "PW_OptimalBlock_SB": l_sb,
                "PW_OptimalBlock_MBB_CBB": l_cb,
            })

    # Compute consensus defensible block lengths:
    #   - T^(1/3) = 142^(1/3) = 5.22 -> L=6 months (2 quarters, standard Hall-Horowitz-Jing / Andrews scaling)
    #   - Regime-aware Politis-White median across trade-count/volatility series
    diag_df = pd.DataFrame(diag_rows)
    diag_df.to_csv(out_dir / "02_temporal_dependence_and_optimal_block.csv", index=False)

    # Pre-compute monthly vectors for named rules & all 49 WRC rules
    net_vecs = {rname: mo_sum(rmask, "NetPnL_True") for rname, rmask in diag_rules}
    cnt_vecs = {rname: mo_cnt(rmask) for rname, rmask in diag_rules}
    st_vecs = {rname: mo_sum(rmask, "IsStop") for rname, rmask in diag_rules}

    mat_49_net = np.vstack([mo_sum(rm, "NetPnL_True") for _, rm in rules49])  # (49, 142)
    mat_49_st = np.vstack([mo_sum(rm, "IsStop") for _, rm in rules49])        # (49, 142)
    mat_49_cnt = np.vstack([mo_cnt(rm) for _, rm in rules49])                 # (49, 142)

    # Also compute Politis-White L* across all 49 rules' NetUSD and |NetUSD|
    pw_49_net_sb = [politis_white_optimal_block(mat_49_net[i])[0] for i in range(len(rules49))]
    pw_49_abs_sb = [politis_white_optimal_block(np.abs(mat_49_net[i]))[0] for i in range(len(rules49))]
    L_star_rule_net = max(2, int(np.ceil(np.median(pw_49_net_sb))))
    L_star_rule_vol = max(2, int(np.ceil(np.median(pw_49_abs_sb))))

    # ------------------------------------------------------------------
    # CSV 03 & CSV 04: Full Block-Length Sensitivity Sweep (B = 5,000)
    #   Methods: IID (L=1 baseline), Moving Block Bootstrap (MBB), Stationary Bootstrap (SB),
    #            and Circular Block Bootstrap (CBB)
    #   Block lengths: L in [1, 2, 3, 4, 6, 9, 12] (plus explicit T^(1/3) ~ 5)
    # ------------------------------------------------------------------
    B_BOOT = 5000
    block_lengths = [1, 2, 3, 4, 5, 6, 9, 12]

    boot_rows = []
    wrc_rows = []

    target_specs = [
        ("Filter B NetUSD", "SingleNet", net_vecs["B_FilterB_Proposed"], None, None, None),
        ("Filter A NetUSD", "SingleNet", net_vecs["A_D_and_RSI10_or_H1"], None, None, None),
        ("H_str (D[1,3)&H1>=5) NetUSD", "SingleNet", net_vecs["H_str_D_and_H1_ge_5"], None, None, None),
        ("Phys_H5 (Dbps>=6&D<3&H1>=5) NetUSD", "SingleNet", net_vecs["Phys_H5_Dbps6_D3_H1ge5"], None, None, None),
        ("H (D[1,3)&H1>0) NetUSD", "SingleNet", net_vecs["H_D_and_H1_gt_0"], None, None, None),
        ("A0 (D[1,3)) NetUSD", "SingleNet", net_vecs["A0_D_1_3"], None, None, None),
        ("Diff: Filter B minus Filter A (NetUSD)", "DiffNet", net_vecs["B_FilterB_Proposed"] - net_vecs["A_D_and_RSI10_or_H1"], None, None, None),
        ("Diff: Filter B minus H_str (NetUSD)", "DiffNet", net_vecs["B_FilterB_Proposed"] - net_vecs["H_str_D_and_H1_ge_5"], None, None, None),
        ("Diff: H_str minus A0 (NetUSD)", "DiffNet", net_vecs["H_str_D_and_H1_ge_5"] - net_vecs["A0_D_1_3"], None, None, None),
        ("Diff: StopRate(B) minus StopRate(A) (pp)", "DiffStopRate", st_vecs["B_FilterB_Proposed"], cnt_vecs["B_FilterB_Proposed"], st_vecs["A_D_and_RSI10_or_H1"], cnt_vecs["A_D_and_RSI10_or_H1"]),
        ("Diff: StopRate(H_str) minus StopRate(A0) (pp)", "DiffStopRate", st_vecs["H_str_D_and_H1_ge_5"], cnt_vecs["H_str_D_and_H1_ge_5"], st_vecs["A0_D_1_3"], cnt_vecs["A0_D_1_3"]),
    ]

    wrc_benchmarks = [
        ("vs_Zero ($0 Breakeven)", np.zeros(T, dtype=np.float64)),
        ("vs_A0 (D[1,3) Net)", net_vecs["A0_D_1_3"]),
    ]

    # Run deterministic scheme x block length grid
    scheme_configs: List[Tuple[str, int]] = [("Phase2_IID_Months", 1)]
    for scheme in ["MovingBlock_MBB", "Stationary_SB", "CircularBlock_CBB"]:
        for L in block_lengths:
            if L == 1:
                continue  # L=1 is identical to IID
            scheme_configs.append((scheme, L))

    for idx_cfg, (scheme, L) in enumerate(scheme_configs):
        rng = np.random.default_rng(SEED + 1000 * idx_cfg + L)
        if scheme == "Phase2_IID_Months":
            bidx = generate_iid_indices(T, B_BOOT, rng)
        elif scheme == "MovingBlock_MBB":
            bidx = generate_mbb_indices(T, L, B_BOOT, rng)
        elif scheme == "Stationary_SB":
            bidx = generate_stationary_bootstrap_indices(T, float(L), B_BOOT, rng)
        else:
            bidx = generate_cbb_indices(T, L, B_BOOT, rng)

        # --- Part A: Strategy CI & P(>0) sensitivity ---
        for tname, ttype, v1, c1, v2, c2 in target_specs:
            if ttype in ("SingleNet", "DiffNet"):
                obs = float(v1.sum())
                bvals = v1[bidx].sum(axis=1)
                lo, hi = np.percentile(bvals, [2.5, 97.5])
                p_pos = float(np.mean(bvals > 0.0))
                p_val_1s = float((np.sum(bvals <= 0.0) + 1) / (B_BOOT + 1))
                ci_excl_zero = bool(lo > 0.0 or hi < 0.0)
                boot_rows.append({
                    "BootstrapScheme": scheme,
                    "BlockLength_Months": L,
                    "B_Replicates": B_BOOT,
                    "Target": tname,
                    "TargetType": ttype,
                    "Observed": round(obs, 3),
                    "Boot_Mean": round(float(bvals.mean()), 3),
                    "Boot_Median": round(float(np.median(bvals)), 3),
                    "Boot_SE": round(float(bvals.std(ddof=1)), 3),
                    "CI95_Low": round(float(lo), 3),
                    "CI95_High": round(float(hi), 3),
                    "CI95_Width": round(float(hi - lo), 3),
                    "CI95_Excludes_Zero": int(ci_excl_zero),
                    "Prob_Gt_Zero_Pct": round(100.0 * p_pos, 2),
                    "OneSided_p_AgainstZero": round(p_val_1s, 6),
                })
            else:
                # Ratio difference in percentage points (lower is better!)
                obs = 100.0 * (float(v1.sum()) / max(1.0, float(c1.sum())) - float(v2.sum()) / max(1.0, float(c2.sum())))
                r1 = v1[bidx].sum(axis=1) / np.maximum(1.0, c1[bidx].sum(axis=1))
                r2 = v2[bidx].sum(axis=1) / np.maximum(1.0, c2[bidx].sum(axis=1))
                bvals = 100.0 * (r1 - r2)
                lo, hi = np.percentile(bvals, [2.5, 97.5])
                p_neg = float(np.mean(bvals < 0.0))
                p_val_1s = float((np.sum(bvals >= 0.0) + 1) / (B_BOOT + 1))
                ci_excl_zero = bool(lo > 0.0 or hi < 0.0)
                boot_rows.append({
                    "BootstrapScheme": scheme,
                    "BlockLength_Months": L,
                    "B_Replicates": B_BOOT,
                    "Target": tname,
                    "TargetType": ttype,
                    "Observed": round(obs, 4),
                    "Boot_Mean": round(float(bvals.mean()), 4),
                    "Boot_Median": round(float(np.median(bvals)), 4),
                    "Boot_SE": round(float(bvals.std(ddof=1)), 4),
                    "CI95_Low": round(float(lo), 4),
                    "CI95_High": round(float(hi), 4),
                    "CI95_Width": round(float(hi - lo), 4),
                    "CI95_Excludes_Zero": int(ci_excl_zero),
                    "Prob_Gt_Zero_Pct": round(100.0 * p_neg, 2),  # For StopRate diff: Prob(<0, i.e. lower stop rate)
                    "OneSided_p_AgainstZero": round(p_val_1s, 6),
                })

        # --- Part B: White's (2000) Reality Check + Studentized Max-T + Hansen (2005) SPA ---
        # Run across all 49 pre-registered rules preserving exact temporal dependence via bidx!
        nw_lag = max(0, L - 1) if L > 1 else 0
        for bench_lbl, bench_vec in wrc_benchmarks:
            diff_mat = mat_49_net - bench_vec[None, :]  # (49, 142)
            obs_means = diff_mat.mean(axis=1)           # (49,)
            obs_sds = diff_mat.std(axis=1, ddof=1)      # (49,)
            hac_se = newey_west_longrun_se(diff_mat, lag=nw_lag)  # (49,)

            # 1) Unstudentized White (2000) Max-Mean statistic: V = max_k sqrt(T) * mean_k
            obs_v_vec = np.sqrt(T) * obs_means
            best_v_idx = int(np.argmax(obs_v_vec))
            obs_max_v = float(obs_v_vec[best_v_idx])

            # 2) Studentized Max-T (standard SD & HAC SE)
            with np.errstate(divide="ignore", invalid="ignore"):
                obs_t_vec = np.where(obs_sds > 1e-12, np.sqrt(T) * obs_means / obs_sds, -999.0)
                obs_thac_vec = np.where(hac_se > 1e-12, obs_means / hac_se, -999.0)
            best_t_idx = int(np.argmax(obs_t_vec))
            obs_max_t = float(obs_t_vec[best_t_idx])
            best_thac_idx = int(np.argmax(obs_thac_vec))
            obs_max_thac = float(obs_thac_vec[best_thac_idx])

            # Standard WRC null recentering: d_k - mean(d_k) (Least Favorable Configuration, White 2000)
            centered_lfc = diff_mat - obs_means[:, None]

            # Hansen (2005) SPA consistent recentering: only shift models NOT clearly inferior
            # mu_k^c = mean_k * I{ mean_k / hac_se_k >= -sqrt(2 * log(log(T))) }
            spa_thresh = -np.sqrt(2.0 * np.log(np.log(max(T, 16))))
            mu_spa = np.where(obs_thac_vec >= spa_thresh, obs_means, 0.0)
            centered_spa = diff_mat - mu_spa[:, None]

            # Vectorized chunked evaluation over B_BOOT replicates for low RAM & high speed
            max_v_boot = np.empty(B_BOOT, dtype=np.float64)
            max_t_boot = np.empty(B_BOOT, dtype=np.float64)
            max_thac_boot = np.empty(B_BOOT, dtype=np.float64)
            max_spa_t_boot = np.empty(B_BOOT, dtype=np.float64)

            chunk = 250
            with np.errstate(divide="ignore", invalid="ignore"):
                for b0 in range(0, B_BOOT, chunk):
                    b1 = min(B_BOOT, b0 + chunk)
                    sub_idx = bidx[b0:b1]  # (C, T)
                    # LFC centered sample: (49, C, T)
                    samp = centered_lfc[:, sub_idx]
                    bm = samp.mean(axis=2)          # (49, C)
                    bs = samp.std(axis=2, ddof=1)   # (49, C)

                    bv = np.sqrt(T) * bm
                    bt = np.where(bs > 1e-12, np.sqrt(T) * bm / bs, -999.0)
                    bthac = np.where(hac_se[:, None] > 1e-12, bm / hac_se[:, None], -999.0)

                    max_v_boot[b0:b1] = np.max(bv, axis=0)
                    max_t_boot[b0:b1] = np.max(bt, axis=0)
                    max_thac_boot[b0:b1] = np.max(bthac, axis=0)

                    # Hansen SPA consistent recentering
                    samp_spa = centered_spa[:, sub_idx]
                    bm_spa = samp_spa.mean(axis=2)
                    bspa = np.where(hac_se[:, None] > 1e-12, bm_spa / hac_se[:, None], -999.0)
                    max_spa_t_boot[b0:b1] = np.max(bspa, axis=0)

            p_wrc_mean = float((np.sum(max_v_boot >= obs_max_v) + 1) / (B_BOOT + 1))
            p_wrc_maxt = float((np.sum(max_t_boot >= obs_max_t) + 1) / (B_BOOT + 1))
            p_wrc_hac = float((np.sum(max_thac_boot >= obs_max_thac) + 1) / (B_BOOT + 1))
            p_spa_hac = float((np.sum(max_spa_t_boot >= obs_max_thac) + 1) / (B_BOOT + 1))

            wrc_rows.append({
                "BootstrapScheme": scheme,
                "BlockLength_Months": L,
                "B_Replicates": B_BOOT,
                "Benchmark": bench_lbl,
                "BestRule_MaxMean": rules49[best_v_idx][0],
                "BestRule_DiffNetUSD": round(float(diff_mat[best_v_idx].sum()), 2),
                "Obs_MaxMean_sqrtT": round(obs_max_v, 3),
                "Crit95_MaxMean": round(float(np.percentile(max_v_boot, 95)), 3),
                "WRC_p_White2000_MaxMean": round(p_wrc_mean, 6),
                "BestRule_MaxT": rules49[best_t_idx][0],
                "Obs_MaxT_Studentized": round(obs_max_t, 3),
                "Crit95_MaxT": round(float(np.percentile(max_t_boot, 95)), 3),
                "WRC_p_Studentized_MaxT": round(p_wrc_maxt, 6),
                "BestRule_HAC_T": rules49[best_thac_idx][0],
                "Obs_MaxT_HAC": round(obs_max_thac, 3),
                "Crit95_MaxT_HAC": round(float(np.percentile(max_thac_boot, 95)), 3),
                "WRC_p_HAC_LFC": round(p_wrc_hac, 6),
                "Hansen_SPA_p_Consistent": round(p_spa_hac, 6),
                "PW_MedianOptimalL_Net49": L_star_rule_net,
                "PW_MedianOptimalL_Vol49": L_star_rule_vol,
            })

    boot_df = pd.DataFrame(boot_rows)
    wrc_df = pd.DataFrame(wrc_rows)
    boot_df.to_csv(out_dir / "03_bootstrap_block_length_sensitivity.csv", index=False)
    wrc_df.to_csv(out_dir / "04_whites_reality_check_temporal_sensitivity.csv", index=False)
    return diag_df, boot_df, wrc_df
