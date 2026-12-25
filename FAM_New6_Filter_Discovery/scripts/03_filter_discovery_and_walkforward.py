#!/usr/bin/env python3
"""
FAM New6 Filter Discovery — Script 03: Univariate & Multivariate Filter Discovery,
3-Tier Retention Evaluation (30%, 50%, 70%), Purged Walk-Forward & Centered MBB Hypothesis Testing.
Tasks 6, 7, 8, 9.
"""
from __future__ import annotations

import json
import pathlib
import warnings
from typing import Callable, Dict, List, Optional, Tuple

import numpy as np
import pandas as pd
from scipy import stats
from sklearn.ensemble import GradientBoostingClassifier
from sklearn.linear_model import LogisticRegression, Ridge
from sklearn.preprocessing import StandardScaler

warnings.filterwarnings("ignore")

REPO_ROOT = pathlib.Path("/home/user/FAM")
OUT_ROOT = REPO_ROOT / "FAM_New6_Filter_Discovery"
RES_DIR = OUT_ROOT / "results"
TMP_ROOT = pathlib.Path("/tmp/fam_new6_raw")

SEED = 20261225
WF_YEARS = [2018, 2019, 2020, 2021, 2022, 2023, 2024, 2025, 2026]

# Pre-specified orthogonal clean domain features for regularized OOS statistical models (NO peeking, NO forming, NO raw USD!)
ML_DOMAIN_FEATURES = [
    "M30_ADXSlope5",
    "M15_ADX_AgainstOnly",
    "M30_DIGap",
    "DI_AgainstCount",
    "DI_SumAgainstMag_HTF",
    "TrendAgainstCount",
    "M1_EMA200Slope5ATR_Dir",
    "EMA200_MeanDistATR_Dir_HTF",
    "log_D_bps",
    "D_bps_excess_20",
    "log_H4_ATR_bps",
    "SpreadToLadderD",
    "RoomMin_H1H4",
    "DC_ExactScaleCount",
    "Gann_M5_SlopeATR_Dir",
    "M30_Stoch_D_Dir",
]


def add_model_transforms(df: pd.DataFrame) -> pd.DataFrame:
    out = df.copy()
    # Exact 6,341 report 5-flag Anti-Collision score (reproduced identically from r04_filters_adaptive_wf_stats.py)
    out["BadFlags_6341"] = (
        (out["M15_RSI_Dir"] < -15.0).astype(int)
        + (out["M30_CCI_Dir"] < -120.0).astype(int)
        + (out["M15_BB_Pos_Dir"] < -0.38).astype(int)
        + (out["DI_AgainstCount"] >= 5).astype(int)
        + (out["TrendAgainstCount"] >= 4).astype(int)
    )
    out["log_D_bps"] = np.log(out["D_bps"].clip(lower=0.5))
    out["D_bps_excess_20"] = np.maximum(0.0, out["D_bps"] - 20.0)
    out["log_H4_ATR_bps"] = np.log(out["H4_ATR_bps"].clip(lower=1.0))
    return out


def compute_closedt_maxdd_fast(profits: np.ndarray, close_order: np.ndarray) -> float:
    if len(profits) == 0:
        return 0.0
    p_ord = profits[close_order]
    eq = np.cumsum(p_ord)
    eq_full = np.empty(len(eq) + 1, dtype=float)
    eq_full[0] = 0.0
    eq_full[1:] = eq
    peak = np.maximum.accumulate(eq_full)
    return float(np.max(peak - eq_full))


def subset_metrics(df: pd.DataFrame, mask: np.ndarray, base_n: int, base_tp: int, base_clean: int) -> Dict:
    sub = df.loc[mask]
    n = int(len(sub))
    rem = int(base_n - n)
    ret_pct = 100.0 * n / base_n if base_n > 0 else 0.0
    if n == 0:
        return {
            "N_Kept": 0, "N_Removed": rem, "Ret_Pct": 0.0,
            "TP_Kept": 0, "TP_Ret_Pct": 0.0, "CleanTP_Kept": 0, "CleanTP_Ret_Pct": 0.0,
            "Stops": 0, "StopRate_Pct": np.nan, "Step4Exact": 0, "Step4Exact_Pct": np.nan,
            "Step4Plus": 0, "Step4Plus_Pct": np.nan, "Step5": 0, "Step5_Pct": np.nan,
            "GP_USD": 0.0, "GL_USD": 0.0, "Net_USD": 0.0, "PF": np.nan, "Exp_USD": np.nan,
            "MaxDD_USD": 0.0, "Ret_to_MaxDD": np.nan, "ExTop10_Net_USD": 0.0, "BUY_Pct": np.nan,
        }
    profits = sub["FinalProfit"].to_numpy(dtype=float)
    gp = float(profits[profits > 0].sum())
    gl = float(-profits[profits < 0].sum())
    net = float(profits.sum())
    pf = gp / gl if gl > 0 else np.inf
    exp = net / n
    stops = int(sub["Y_Stop"].sum())
    s4e = int(sub["Y_Step4Exact"].sum())
    s4p = int(sub["Y_Step4Plus"].sum())
    s5 = int(sub["Y_Step5"].sum())
    tp_k = int(sub["Y_TP"].sum())
    clean_k = int(((sub["Y_Stop"] == 0) & (sub["Y_Step4Plus"] == 0)).sum())

    # Exact CloseDT MaxDD
    close_ord = np.argsort(sub["CloseTime_ns"].to_numpy(), kind="mergesort")
    mdd = compute_closedt_maxdd_fast(profits, close_ord)
    r2dd = net / mdd if mdd > 0 else np.inf
    top10 = float(np.sort(profits)[-10:].sum()) if n >= 10 else float(profits[profits > 0].sum())
    extop10 = net - top10
    buy_pct = 100.0 * float(sub["IsBUY"].mean())

    return {
        "N_Kept": n,
        "N_Removed": rem,
        "Ret_Pct": round(ret_pct, 2),
        "TP_Kept": tp_k,
        "TP_Ret_Pct": round(100.0 * tp_k / base_tp, 2) if base_tp > 0 else np.nan,
        "CleanTP_Kept": clean_k,
        "CleanTP_Ret_Pct": round(100.0 * clean_k / base_clean, 2) if base_clean > 0 else np.nan,
        "Stops": stops,
        "StopRate_Pct": round(100.0 * stops / n, 4),
        "Step4Exact": s4e,
        "Step4Exact_Pct": round(100.0 * s4e / n, 4),
        "Step4Plus": s4p,
        "Step4Plus_Pct": round(100.0 * s4p / n, 4),
        "Step5": s5,
        "Step5_Pct": round(100.0 * s5 / n, 4),
        "GP_USD": round(gp, 2),
        "GL_USD": round(gl, 2),
        "Net_USD": round(net, 2),
        "PF": round(pf, 4) if np.isfinite(pf) else 999.0,
        "Exp_USD": round(exp, 4),
        "MaxDD_USD": round(mdd, 2),
        "Ret_to_MaxDD": round(r2dd, 4) if np.isfinite(r2dd) else 999.0,
        "ExTop10_Net_USD": round(extop10, 2),
        "BUY_Pct": round(buy_pct, 2),
    }


def bh_fdr(pvals: np.ndarray) -> np.ndarray:
    p = np.asarray(pvals, dtype=float)
    q = np.full(len(p), np.nan)
    v = np.isfinite(p)
    pv = p[v]
    m = len(pv)
    if m == 0:
        return q
    order = np.argsort(pv)
    ranked = pv[order]
    adj = np.minimum.accumulate((ranked * m / np.arange(1, m + 1))[::-1])[::-1]
    out = np.empty(m)
    out[order] = np.clip(adj, 0.0, 1.0)
    q[v] = out
    return q


def holm_bonferroni(pvals: np.ndarray) -> np.ndarray:
    p = np.asarray(pvals, dtype=float)
    h = np.full(len(p), np.nan)
    v = np.isfinite(p)
    pv = p[v]
    m = len(pv)
    if m == 0:
        return h
    order = np.argsort(pv)
    ranked = pv[order]
    adj = np.maximum.accumulate(ranked * (m - np.arange(m)))
    out = np.empty(m)
    out[order] = np.clip(adj, 0.0, 1.0)
    h[v] = out
    return h


def precompute_mbb_indices(n: int, block_len: int, n_boot: int, seed: int) -> np.ndarray:
    """Precompute identical MBB resample indices across all filters for paired comparison & speed."""
    rng = np.random.default_rng(seed)
    n_blocks = int(np.ceil(n / block_len))
    max_start = n - block_len + 1
    starts = rng.integers(0, max_start, size=(n_boot, n_blocks))
    offsets = np.arange(block_len)
    idx = (starts[:, :, None] + offsets[None, None, :]).reshape(n_boot, -1)[:, :n]
    return idx


def centered_mbb_paired_test(
    mask: np.ndarray,
    y_stop: np.ndarray,
    y_s4: np.ndarray,
    y_s5: np.ndarray,
    profits: np.ndarray,
    boot_idx: np.ndarray,
) -> Dict:
    """
    Repaired Centered Moving-Block Bootstrap (exact Phase 5.3 methodology)
    for paired differences: Metric(Kept Subset) - Metric(Full Control).
    """
    m = mask.astype(float)
    n_all = len(m)
    n_k = float(m.sum())
    if n_k < 10 or n_k == n_all:
        return {
            "dStop_pp": 0.0, "dStop_CI95_Lo": 0.0, "dStop_CI95_Hi": 0.0, "dStop_p2": 1.0, "dStop_p1": 1.0,
            "dStep4_pp": 0.0, "dStep4_CI95_Lo": 0.0, "dStep4_CI95_Hi": 0.0, "dStep4_p2": 1.0, "dStep4_p1": 1.0,
            "dStep5_pp": 0.0, "dStep5_CI95_Lo": 0.0, "dStep5_CI95_Hi": 0.0, "dStep5_p2": 1.0, "dStep5_p1": 1.0,
            "dExp_USD": 0.0, "dExp_CI95_Lo": 0.0, "dExp_CI95_Hi": 0.0, "dExp_p2": 1.0, "dExp_p1": 1.0,
            "dPF": 0.0, "dPF_CI95_Lo": 0.0, "dPF_CI95_Hi": 0.0, "dPF_p2": 1.0, "dPF_p1": 1.0,
        }

    pos_p = np.where(profits > 0, profits, 0.0)
    neg_p = np.where(profits < 0, -profits, 0.0)

    # Observed differences
    obs_dstop = 100.0 * (float((m * y_stop).sum()) / n_k - float(y_stop.mean()))
    obs_ds4 = 100.0 * (float((m * y_s4).sum()) / n_k - float(y_s4.mean()))
    obs_ds5 = 100.0 * (float((m * y_s5).sum()) / n_k - float(y_s5.mean()))
    obs_dexp = float((m * profits).sum()) / n_k - float(profits.mean())
    pf_all = float(pos_p.sum()) / float(neg_p.sum())
    gl_k = float((m * neg_p).sum())
    pf_k = float((m * pos_p).sum()) / gl_k if gl_k > 0 else np.nan
    obs_dpf = pf_k - pf_all if np.isfinite(pf_k) else np.nan

    # Vectorized bootstrap in chunks to keep RAM tiny
    B = boot_idx.shape[0]
    b_dstop = np.empty(B, dtype=float)
    b_ds4 = np.empty(B, dtype=float)
    b_ds5 = np.empty(B, dtype=float)
    b_dexp = np.empty(B, dtype=float)
    b_dpf = np.empty(B, dtype=float)

    chunk = 500
    for i0 in range(0, B, chunk):
        idx = boot_idx[i0 : i0 + chunk]
        mb = m[idx]
        nk = np.maximum(mb.sum(axis=1), 1.0)

        sb = y_stop[idx]
        b_dstop[i0 : i0 + chunk] = 100.0 * ((mb * sb).sum(axis=1) / nk - sb.mean(axis=1))

        s4b = y_s4[idx]
        b_ds4[i0 : i0 + chunk] = 100.0 * ((mb * s4b).sum(axis=1) / nk - s4b.mean(axis=1))

        s5b = y_s5[idx]
        b_ds5[i0 : i0 + chunk] = 100.0 * ((mb * s5b).sum(axis=1) / nk - s5b.mean(axis=1))

        pb = profits[idx]
        b_dexp[i0 : i0 + chunk] = (mb * pb).sum(axis=1) / nk - pb.mean(axis=1)

        posb = pos_p[idx]
        negb = neg_p[idx]
        pf_all_b = posb.sum(axis=1) / np.maximum(negb.sum(axis=1), 1e-9)
        neg_kb = (mb * negb).sum(axis=1)
        pf_k_b = np.where(neg_kb > 1e-9, (mb * posb).sum(axis=1) / np.maximum(neg_kb, 1e-9), np.nan)
        b_dpf[i0 : i0 + chunk] = pf_k_b - pf_all_b

    def summarize(arr: np.ndarray, obs: float, lower_better: bool) -> Tuple[float, float, float, float]:
        valid = arr[np.isfinite(arr)]
        if len(valid) < 100 or not np.isfinite(obs):
            return np.nan, np.nan, np.nan, np.nan
        ci_lo, ci_hi = np.percentile(valid, [2.5, 97.5])
        # Centered under H0: null_dist = boot - boot_mean (or boot - obs; both asymptotically equivalent, Phase 5.3 centers by obs)
        centered = valid - np.mean(valid)
        p2 = float((1 + np.sum(np.abs(centered) >= abs(obs))) / (len(valid) + 1))
        if lower_better:
            p1 = float((1 + np.sum(centered <= obs)) / (len(valid) + 1))
        else:
            p1 = float((1 + np.sum(centered >= obs)) / (len(valid) + 1))
        return round(float(ci_lo), 4), round(float(ci_hi), 4), round(p2, 5), round(p1, 5)

    st_lo, st_hi, st_p2, st_p1 = summarize(b_dstop, obs_dstop, lower_better=True)
    s4_lo, s4_hi, s4_p2, s4_p1 = summarize(b_ds4, obs_ds4, lower_better=True)
    s5_lo, s5_hi, s5_p2, s5_p1 = summarize(b_ds5, obs_ds5, lower_better=True)
    ex_lo, ex_hi, ex_p2, ex_p1 = summarize(b_dexp, obs_dexp, lower_better=False)
    pf_lo, pf_hi, pf_p2, pf_p1 = summarize(b_dpf, obs_dpf, lower_better=False)

    return {
        "dStop_pp": round(obs_dstop, 4), "dStop_CI95_Lo": st_lo, "dStop_CI95_Hi": st_hi, "dStop_p2": st_p2, "dStop_p1": st_p1,
        "dStep4_pp": round(obs_ds4, 4), "dStep4_CI95_Lo": s4_lo, "dStep4_CI95_Hi": s4_hi, "dStep4_p2": s4_p2, "dStep4_p1": s4_p1,
        "dStep5_pp": round(obs_ds5, 4), "dStep5_CI95_Lo": s5_lo, "dStep5_CI95_Hi": s5_hi, "dStep5_p2": s5_p2, "dStep5_p1": s5_p1,
        "dExp_USD": round(obs_dexp, 4), "dExp_CI95_Lo": ex_lo, "dExp_CI95_Hi": ex_hi, "dExp_p2": ex_p2, "dExp_p1": ex_p1,
        "dPF": round(obs_dpf, 4) if np.isfinite(obs_dpf) else np.nan, "dPF_CI95_Lo": pf_lo, "dPF_CI95_Hi": pf_hi, "dPF_p2": pf_p2, "dPF_p1": pf_p1,
    }


def fisher_kept_vs_removed(mask: np.ndarray, y: np.ndarray) -> Tuple[float, float]:
    """One-sided Fisher exact test: H1 = Kept has LOWER event rate than Removed. Returns (odds_ratio, p_one_sided)."""
    k1 = int(y[mask].sum())
    k0 = int((~y[mask].astype(bool)).sum())
    r1 = int(y[~mask].sum())
    r0 = int((~y[~mask].astype(bool)).sum())
    if (k1 + k0) == 0 or (r1 + r0) == 0:
        return np.nan, 1.0
    or_val, p_val = stats.fisher_exact([[k1, k0], [r1, r0]], alternative="less")
    return round(float(or_val), 4) if np.isfinite(or_val) else 999.0, round(float(p_val), 5)


def compute_rank_composite(train_df: pd.DataFrame, apply_df: pd.DataFrame, spec: List[Tuple[str, int]]) -> np.ndarray:
    """
    Zero-weight-fitting rank-percentile composite risk score calibrated strictly on train_df.
    spec: list of (col, sign) where sign=+1 means higher col = higher risk, sign=-1 means lower col = higher risk.
    """
    scores = np.zeros(len(apply_df), dtype=float)
    for col, sgn in spec:
        tr_vals = np.sort(train_df[col].dropna().to_numpy(dtype=float))
        med = float(np.median(tr_vals))
        ap_vals = apply_df[col].fillna(med).to_numpy(dtype=float)
        # Empirical CDF rank strictly against train_df (zero lookahead!)
        pct = np.searchsorted(tr_vals, ap_vals, side="right") / max(len(tr_vals), 1)
        if sgn < 0:
            pct = 1.0 - pct
        scores += pct
    return scores / len(spec)


def fit_predict_ml_score(train_df: pd.DataFrame, apply_df: pd.DataFrame, model_kind: str) -> np.ndarray:
    """Fit strictly regularized OOS statistical model on train_df and return risk score on apply_df."""
    meds = train_df[ML_DOMAIN_FEATURES].median()
    X_tr = train_df[ML_DOMAIN_FEATURES].fillna(meds).to_numpy(dtype=float)
    X_ap = apply_df[ML_DOMAIN_FEATURES].fillna(meds).to_numpy(dtype=float)

    scaler = StandardScaler()
    X_tr_s = np.clip(scaler.fit_transform(X_tr), -4.0, 4.0)
    X_ap_s = np.clip(scaler.transform(X_ap), -4.0, 4.0)

    if model_kind == "logit_badtail":
        y = train_df["Y_BadTail"].to_numpy(dtype=int)
        clf = LogisticRegression(C=0.15, max_iter=500, random_state=SEED)
        clf.fit(X_tr_s, y)
        return clf.predict_proba(X_ap_s)[:, 1]
    elif model_kind == "logit_stops5":
        y = ((train_df["Y_Stop"] == 1) | (train_df["Y_Step5"] == 1)).astype(int).to_numpy()
        clf = LogisticRegression(C=0.10, max_iter=500, random_state=SEED)
        clf.fit(X_tr_s, y)
        return clf.predict_proba(X_ap_s)[:, 1]
    elif model_kind == "ridge_ordinal":
        y = train_df["Y_RiskOrdinal"].to_numpy(dtype=float)
        reg = Ridge(alpha=150.0, random_state=SEED)
        reg.fit(X_tr_s, y)
        return reg.predict(X_ap_s)
    elif model_kind == "shallow_gbt":
        y = train_df["Y_BadTail"].to_numpy(dtype=int)
        clf = GradientBoostingClassifier(
            max_depth=2, n_estimators=40, learning_rate=0.05,
            min_samples_leaf=max(50, int(0.08 * len(train_df))),
            subsample=0.8, random_state=SEED,
        )
        clf.fit(X_tr_s, y)
        return clf.predict_proba(X_ap_s)[:, 1]
    raise ValueError(model_kind)


def run_purged_wf_mask(
    df: pd.DataFrame,
    mask_fn: Callable[[pd.DataFrame, pd.DataFrame], np.ndarray],
) -> Tuple[np.ndarray, int, List[Dict]]:
    """
    Run strict Purged Expanding Walk-Forward over WF_YEARS (2018..2026).
    For each test year Y:
      train = completed setups with CloseTime < YYYY-01-01 00:00:00 (strictly purged, zero overlap!)
      test  = completed setups with EntryYear == Y
    Returns:
      - boolean mask aligned to df (True on test-year kept setups; False outside WF_YEARS or rejected)
      - count of purged trades across all folds
      - per-year fold detail list
    """
    wf_mask = np.zeros(len(df), dtype=bool)
    total_purged = 0
    fold_details = []

    for yr in WF_YEARS:
        cutoff = pd.Timestamp(f"{yr}-01-01 00:00:00")
        tr_idx = (df["Step1FillTime_dt"] < cutoff) & (df["CloseTime_dt"] < cutoff)
        purged_n = int(((df["Step1FillTime_dt"] < cutoff) & (df["CloseTime_dt"] >= cutoff)).sum())
        total_purged += purged_n
        te_idx = df["EntryYear"] == yr

        tr_df = df.loc[tr_idx]
        te_df = df.loc[te_idx]
        te_keep = mask_fn(tr_df, te_df)
        wf_mask[te_idx.to_numpy()] = te_keep

        # Per-fold stats vs control
        ctrl_exp = float(te_df["FinalProfit"].mean())
        ctrl_sr = 100.0 * float(te_df["Y_Stop"].mean())
        sub = te_df.loc[te_keep]
        k_n = int(len(sub))
        k_exp = float(sub["FinalProfit"].mean()) if k_n > 0 else np.nan
        k_sr = 100.0 * float(sub["Y_Stop"].mean()) if k_n > 0 else np.nan
        fold_details.append({
            "Year": yr,
            "Train_N": int(len(tr_df)),
            "Purged_N": purged_n,
            "Test_Ctrl_N": int(len(te_df)),
            "Test_Kept_N": k_n,
            "Test_Ret_Pct": round(100.0 * k_n / len(te_df), 2),
            "Ctrl_Stops": int(te_df["Y_Stop"].sum()),
            "Kept_Stops": int(sub["Y_Stop"].sum()) if k_n else 0,
            "Ctrl_Step4P": int(te_df["Y_Step4Plus"].sum()),
            "Kept_Step4P": int(sub["Y_Step4Plus"].sum()) if k_n else 0,
            "Ctrl_Net": round(float(te_df["FinalProfit"].sum()), 2),
            "Kept_Net": round(float(sub["FinalProfit"].sum()), 2) if k_n else 0.0,
            "Ctrl_Exp": round(ctrl_exp, 4),
            "Kept_Exp": round(k_exp, 4) if np.isfinite(k_exp) else np.nan,
            "BeatCtrl_Exp": bool(np.isfinite(k_exp) and (k_exp > ctrl_exp)),
            "BeatOrTie_SR": bool(np.isfinite(k_sr) and (k_sr <= ctrl_sr)),
        })
    return wf_mask, total_purged, fold_details


def compute_concurrency_freed_exposure(comp: pd.DataFrame, raw_df: pd.DataFrame, mask: np.ndarray) -> int:
    """Count how many of the 265 concurrency-bypassed raw signals fell inside an active setup that this filter removed."""
    byp = raw_df[raw_df["GateDecision"] == "BYPASSED"][["SignalTime_dt", "Direction"]].copy()
    removed = comp.loc[~mask, ["Step1FillTime_dt", "CloseTime_dt", "Direction"]].copy()
    if len(removed) == 0 or len(byp) == 0:
        return 0
    exposed = 0
    for d in ("BUY", "SELL"):
        bd = byp.loc[byp["Direction"] == d, "SignalTime_dt"].to_numpy()
        rd = removed[removed["Direction"] == d]
        if len(bd) == 0 or len(rd) == 0:
            continue
        opens = rd["Step1FillTime_dt"].to_numpy()
        closes = rd["CloseTime_dt"].to_numpy()
        # A bypassed signal is exposed if any removed same-dir setup was open at SignalTime_dt
        # Vectorized broadcast (sizes <= 160 x 1500 -> tiny)
        hit = ((bd[:, None] >= opens[None, :]) & (bd[:, None] <= closes[None, :])).any(axis=1)
        exposed += int(hit.sum())
    return exposed


def run_part1_univariate_screening(comp: pd.DataFrame) -> pd.DataFrame:
    """
    Task 6 & 7: Systematic Univariate Screening across ALL 9 Indicator Families
    at EXACT 70%, 50%, 30% retention using B1-calibrated thresholds (B2 pure OOS) + Purged WF 2018-2026!
    """
    print("\n[03-Part1] Running systematic 3-tier (70%/50%/30%) univariate screening across all 9 families ...")
    # (Feature, Family, keep_dir: 'low' means keep <= q, 'high' means keep >= q, 'band' means two-sided symmetric quantile trim)
    uni_specs = [
        ("M30_ADXSlope5", "ADX_TrendStrength", "low"),
        ("M15_ADX_AgainstOnly", "ADX_TrendStrength", "low"),
        ("M15_ADX_DirSigned", "ADX_TrendStrength", "high"),
        ("ADX_AgainstOnly_Mean_6TF", "ADX_TrendStrength", "low"),
        ("ADX_AgainstOnly_Mean_HTF", "ADX_TrendStrength", "low"),
        ("M15_ADX", "ADX_NegCtrl_Unsigned", "low"),
        ("DI_AgainstCount", "DI_Directional", "low"),
        ("DI_HTF_AgainstCount", "DI_Directional", "low"),
        ("M30_DIGap", "DI_Directional", "low"),
        ("M30_DI_Aligned", "DI_Directional", "high"),
        ("M15_DI_Aligned", "DI_Directional", "high"),
        ("DI_SumAgainstMag_HTF", "DI_Directional", "low"),
        ("DI_MeanAligned_HTF", "DI_Directional", "high"),
        ("TrendAgainstCount", "EMA_Trend_6TF", "low"),
        ("EMA200_AgainstCount_6TF", "EMA_Trend_6TF", "low"),
        ("EMA200_MeanDistATR_Dir_6TF", "EMA_Trend_6TF", "high"),
        ("M1_EMA200Slope5ATR_Dir", "EMA_Trend_6TF", "high"),
        ("M5_EMA20Slope5ATR_Dir", "EMA_Trend_6TF", "high"),
        ("M5_EMA50Slope5ATR_Dir", "EMA_Trend_6TF", "high"),
        ("D_bps", "ATR_Scale_Band", "band"),
        ("H4_ATR_bps", "ATR_Scale_Spread", "high"),
        ("SpreadToLadderD", "ATR_Scale_Spread", "low"),
        ("M1_ATRRegime", "ATR_Scale_Spread", "high"),
        ("DC_ExactScaleCount", "Divergence_Pivots", "high"),
        ("DC_ExactMaxScaleRank", "Divergence_Pivots", "high"),
        ("DivRSISlope", "Divergence_Pivots", "low"),
        ("DC_QualityScore", "Divergence_NegCtrl", "high"),
        ("RSI_M5_Slope5", "RSI_6TF", "low"),
        ("M15_RSI_Dir", "RSI_6TF", "high"),
        ("RSI_Dir_Mean_HTF", "RSI_6TF", "high"),
        ("Gann_Aligned_Count", "Gann_6TF", "high"),
        ("Gann_M5_SlopeATR_Dir", "Gann_6TF", "high"),
        ("M30_Stoch_D_Dir", "Oscillators_BB_MACD", "high"),
        ("M30_CCI_Dir", "Oscillators_BB_MACD", "high"),
        ("M30_ROC5_ATR_Dir", "Oscillators_BB_MACD", "high"),
        ("M15_BB_Pos_Dir", "Oscillators_BB_MACD", "high"),
        ("RoomMin_H1H4", "Structure_Room", "high"),
        ("RoomAgainstATR_H4", "Structure_Room", "high"),
        ("BadFlags_6341", "Structure_Room", "low"),
    ]

    b1 = comp[comp["SourceBatch"] == "B1"]
    b2 = comp[comp["SourceBatch"] == "B2"]
    wf_base_mask = comp["EntryYear"].isin(WF_YEARS).to_numpy()
    wf_base = comp.loc[wf_base_mask]

    base_n = len(comp)
    base_tp = int(comp["Y_TP"].sum())
    base_clean = int(((comp["Y_Stop"] == 0) & (comp["Y_Step4Plus"] == 0)).sum())

    rows = []
    for feat, fam, mode in uni_specs:
        for tier_pct in (70, 50, 30):
            q_ret = tier_pct / 100.0

            def make_mask_fn(f=feat, m=mode, qr=q_ret):
                def _fn(tr: pd.DataFrame, te: pd.DataFrame) -> np.ndarray:
                    vals_tr = tr[f].dropna().to_numpy(dtype=float)
                    med = float(np.median(vals_tr))
                    vals_te = te[f].fillna(med).to_numpy(dtype=float)
                    if m == "low":
                        thr = float(np.quantile(vals_tr, qr))
                        return vals_te <= thr
                    elif m == "high":
                        thr = float(np.quantile(vals_tr, 1.0 - qr))
                        return vals_te >= thr
                    else:  # two-sided band: trim (1-qr)/2 on lower and upper tails
                        lo = float(np.quantile(vals_tr, (1.0 - qr) / 2.0))
                        hi = float(np.quantile(vals_tr, 1.0 - (1.0 - qr) / 2.0))
                        return (vals_te >= lo) & (vals_te <= hi)
                return _fn

            fn = make_mask_fn()
            # B1-calibrated threshold applied to full & B2 OOS
            full_mask = fn(b1, comp)
            b1_mask = full_mask[comp["SourceBatch"].to_numpy() == "B1"]
            b2_mask = full_mask[comp["SourceBatch"].to_numpy() == "B2"]

            # Compute exact B1 threshold text
            v_b1 = b1[feat].dropna().to_numpy(dtype=float)
            if mode == "low":
                thr_txt = f"{feat} <= {np.quantile(v_b1, q_ret):.4f}"
            elif mode == "high":
                thr_txt = f"{feat} >= {np.quantile(v_b1, 1.0 - q_ret):.4f}"
            else:
                lo_v = np.quantile(v_b1, (1.0 - q_ret) / 2.0)
                hi_v = np.quantile(v_b1, 1.0 - (1.0 - q_ret) / 2.0)
                thr_txt = f"{lo_v:.3f} <= {feat} <= {hi_v:.3f}"

            m_full = subset_metrics(comp, full_mask, base_n, base_tp, base_clean)
            m_b1 = subset_metrics(b1, b1_mask, len(b1), int(b1["Y_TP"].sum()), int(((b1["Y_Stop"] == 0) & (b1["Y_Step4Plus"] == 0)).sum()))
            m_b2 = subset_metrics(b2, b2_mask, len(b2), int(b2["Y_TP"].sum()), int(((b2["Y_Stop"] == 0) & (b2["Y_Step4Plus"] == 0)).sum()))

            # Purged Expanding WF (2018..2026)
            wf_mask, _, wf_folds = run_purged_wf_mask(comp, fn)
            wf_sub_mask = wf_mask[wf_base_mask]
            m_wf = subset_metrics(
                wf_base, wf_sub_mask, len(wf_base),
                int(wf_base["Y_TP"].sum()), int(((wf_base["Y_Stop"] == 0) & (wf_base["Y_Step4Plus"] == 0)).sum()),
            )
            wf_yrs_beat = sum(1 for x in wf_folds if x["BeatCtrl_Exp"])

            _, p_f_stop = fisher_kept_vs_removed(full_mask, comp["Y_Stop"].to_numpy())
            _, p_f_s4 = fisher_kept_vs_removed(full_mask, comp["Y_Step4Plus"].to_numpy())
            _, p_f_s5 = fisher_kept_vs_removed(full_mask, comp["Y_Step5"].to_numpy())

            rows.append({
                "Feature": feat,
                "Family": fam,
                "Mode": mode,
                "Target_Tier": f"Tier_{tier_pct}",
                "B1_Rule": thr_txt,
                "Full_Kept": m_full["N_Kept"],
                "Full_Removed": m_full["N_Removed"],
                "Full_Ret_Pct": m_full["Ret_Pct"],
                "Full_TP_Ret_Pct": m_full["TP_Ret_Pct"],
                "Full_Stops": m_full["Stops"],
                "Full_StopRate_Pct": m_full["StopRate_Pct"],
                "Full_Step4Plus_Pct": m_full["Step4Plus_Pct"],
                "Full_Step5_Pct": m_full["Step5_Pct"],
                "Full_Net_USD": m_full["Net_USD"],
                "Full_PF": m_full["PF"],
                "Full_Exp_USD": m_full["Exp_USD"],
                "Full_MaxDD_USD": m_full["MaxDD_USD"],
                "B1_StopRate_Pct": m_b1["StopRate_Pct"],
                "B1_Step4P_Pct": m_b1["Step4Plus_Pct"],
                "B1_Exp_USD": m_b1["Exp_USD"],
                "B2_OOS_Ret_Pct": m_b2["Ret_Pct"],
                "B2_OOS_Stops": m_b2["Stops"],
                "B2_OOS_StopRate_Pct": m_b2["StopRate_Pct"],
                "B2_OOS_Step4P_Pct": m_b2["Step4Plus_Pct"],
                "B2_OOS_Step5_Pct": m_b2["Step5_Pct"],
                "B2_OOS_Net_USD": m_b2["Net_USD"],
                "B2_OOS_PF": m_b2["PF"],
                "B2_OOS_Exp_USD": m_b2["Exp_USD"],
                "WF_OOS_Ret_Pct": m_wf["Ret_Pct"],
                "WF_OOS_Stops": m_wf["Stops"],
                "WF_OOS_StopRate_Pct": m_wf["StopRate_Pct"],
                "WF_OOS_Step4P_Pct": m_wf["Step4Plus_Pct"],
                "WF_OOS_Step5_Pct": m_wf["Step5_Pct"],
                "WF_OOS_Net_USD": m_wf["Net_USD"],
                "WF_OOS_PF": m_wf["PF"],
                "WF_OOS_Exp_USD": m_wf["Exp_USD"],
                "WF_OOS_MaxDD_USD": m_wf["MaxDD_USD"],
                "WF_YrsBeatExp_of_9": wf_yrs_beat,
                "Fisher_Stop_p1": p_f_stop,
                "Fisher_Step4P_p1": p_f_s4,
                "Fisher_Step5_p1": p_f_s5,
            })

    uni_df = pd.DataFrame(rows)
    uni_df["Fisher_Stop_q"] = bh_fdr(uni_df["Fisher_Stop_p1"].to_numpy())
    uni_df["Fisher_Step4P_q"] = bh_fdr(uni_df["Fisher_Step4P_p1"].to_numpy())
    uni_df["Fisher_Step5_q"] = bh_fdr(uni_df["Fisher_Step5_p1"].to_numpy())
    uni_df.to_csv(RES_DIR / "03a_univariate_3tiers_screening.csv", index=False)
    return uni_df


def build_candidate_library() -> List[Dict]:
    """
    Complete library of Control, Prior FAM Benchmarks, Top Univariate Rules,
    Interpretable Multivariate Rules, Zero-Weight Rank Composites, and Regularized OOS ML Models
    spanning ALL 3 retention tiers (70%, 50%, 30%) + Ref_HighRet.
    Each candidate provides:
      - id, name, category, target_tier, rule_text, raw_7637_fn (optional), mask_fn(train_df, apply_df)
    """
    rank4_spec = [
        ("M30_ADXSlope5", +1),
        ("M15_ADX_AgainstOnly", +1),
        ("DI_SumAgainstMag_HTF", +1),
        ("DC_ExactScaleCount", -1),
    ]
    rank5_spec = [
        ("M30_ADXSlope5", +1),
        ("M15_ADX_AgainstOnly", +1),
        ("M30_DIGap", +1),
        ("M1_EMA200Slope5ATR_Dir", -1),
        ("H4_ATR_bps", -1),
    ]

    def static(fn: Callable[[pd.DataFrame], np.ndarray]) -> Callable[[pd.DataFrame, pd.DataFrame], np.ndarray]:
        return lambda tr, ap: np.asarray(fn(ap), dtype=bool)

    def rank_fn(spec, q_keep: float, cap_dbps: Optional[float] = None):
        def _fn(tr: pd.DataFrame, ap: pd.DataFrame) -> np.ndarray:
            s_tr = compute_rank_composite(tr, tr, spec)
            s_ap = compute_rank_composite(tr, ap, spec)
            if cap_dbps is not None:
                valid_tr = tr["D_bps"].to_numpy(dtype=float) <= cap_dbps
                # adjust quantile so post-cap retention targets q_keep
                frac_pass = max(float(valid_tr.mean()), 0.5)
                q_adj = min(0.99, q_keep / frac_pass)
                thr = float(np.quantile(s_tr[valid_tr], q_adj))
                return (ap["D_bps"].to_numpy(dtype=float) <= cap_dbps) & (s_ap <= thr)
            thr = float(np.quantile(s_tr, q_keep))
            return s_ap <= thr
        return _fn

    def ml_fn(kind: str, q_keep: float):
        def _fn(tr: pd.DataFrame, ap: pd.DataFrame) -> np.ndarray:
            s_tr = fit_predict_ml_score(tr, tr, kind)
            s_ap = fit_predict_ml_score(tr, ap, kind)
            thr = float(np.quantile(s_tr, q_keep))
            return s_ap <= thr
        return _fn

    cands = [
        # --- CONTROL ---
        dict(
            id="C00_T01_CONTROL", name="New6 Control (T01 Baseline)", category="Control", target_tier="Control_100",
            rule_text="All 2,151 completed setups in New6 (RSI_M5_Slope5 <= -1.3185)",
            mask_fn=static(lambda d: np.ones(len(d), dtype=bool)),
            raw_fn=lambda r: np.ones(len(r), dtype=bool),
            is_dynamic=False,
        ),

        # --- PRIOR FAM BENCHMARKS (Task 10 direct New6 evaluation) ---
        dict(
            id="P01_H5a_DI_LE5", name="Phase5.2/5.3 H5a: DI_AgainstCount <= 5", category="Prior_FAM_Univariate", target_tier="Tier_70",
            rule_text="DI_AgainstCount <= 5",
            mask_fn=static(lambda d: d["DI_AgainstCount"] <= 5),
            raw_fn=lambda r: r["DI_AgainstCount"] <= 5,
            is_dynamic=False,
        ),
        dict(
            id="P02_H4a_CondGann16", name="Phase5.2/5.3 H4a: Conditional Gann (-1.60)", category="Prior_FAM_Multivariate", target_tier="Ref_HighRet",
            rule_text="(RSI_M5_Slope5 <= -1.60) OR (Gann_M15_Aligned == 1)",
            mask_fn=static(lambda d: (d["RSI_M5_Slope5"] <= -1.60) | (d["Gann_M15_Aligned"] == 1)),
            raw_fn=lambda r: (r["RSI_M5_Slope5"] <= -1.60) | (r["Gann_M15_Aligned"] == 1),
            is_dynamic=False,
        ),
        dict(
            id="P03_H4b_CondGann20", name="Phase5.2 H4b: Conditional Gann (-2.00)", category="Prior_FAM_Multivariate", target_tier="Tier_70",
            rule_text="(RSI_M5_Slope5 <= -2.00) OR (Gann_M15_Aligned == 1)",
            mask_fn=static(lambda d: (d["RSI_M5_Slope5"] <= -2.00) | (d["Gann_M15_Aligned"] == 1)),
            raw_fn=lambda r: (r["RSI_M5_Slope5"] <= -2.00) | (r["Gann_M15_Aligned"] == 1),
            is_dynamic=False,
        ),
        dict(
            id="P04_H1c_TrendAg_LE4", name="Phase5.2 H1c: TrendAgainstCount <= 4", category="Prior_FAM_Univariate", target_tier="Ref_HighRet",
            rule_text="TrendAgainstCount <= 4",
            mask_fn=static(lambda d: d["TrendAgainstCount"] <= 4),
            raw_fn=None, is_dynamic=False,
        ),
        dict(
            id="P05_H3d_RoomH4_GE3", name="Phase5.2 H3d: RoomAgainstATR_H4 >= 3.0", category="Prior_FAM_Univariate", target_tier="Tier_50",
            rule_text="RoomAgainstATR_H4 >= 3.0 (NaN kept)",
            mask_fn=static(lambda d: d["RoomAgainstATR_H4"].isna() | (d["RoomAgainstATR_H4"] >= 3.0)),
            raw_fn=None, is_dynamic=False,
        ),
        dict(
            id="P06_6341_F02_Dbps_4_20", name="6341-Report F02: 4.0 <= D_bps <= 20.0", category="Prior_6341_Benchmark", target_tier="Ref_HighRet",
            rule_text="4.0 <= D_bps <= 20.0",
            mask_fn=static(lambda d: (d["D_bps"] >= 4.0) & (d["D_bps"] <= 20.0)),
            raw_fn=lambda r: (r["RawD_bps"] >= 4.0) & (r["RawD_bps"] <= 20.0),
            is_dynamic=False,
        ),
        dict(
            id="P07_6341_F07_Hybrid70", name="6341-Report F07: D_bps[3.5,22] & BadFlags<=3", category="Prior_6341_Benchmark", target_tier="Tier_70",
            rule_text="3.5 <= D_bps <= 22.0 AND BadFlags_6341 <= 3",
            mask_fn=static(lambda d: (d["D_bps"] >= 3.5) & (d["D_bps"] <= 22.0) & (d["BadFlags_6341"] <= 3)),
            raw_fn=None, is_dynamic=False,
        ),
        dict(
            id="P08_6341_F14_Hybrid41", name="6341-Report F14: D_bps[5.0,19] & BadFlags<=2", category="Prior_6341_Benchmark", target_tier="Tier_50",
            rule_text="5.0 <= D_bps <= 19.0 AND BadFlags_6341 <= 2",
            mask_fn=static(lambda d: (d["D_bps"] >= 5.0) & (d["D_bps"] <= 19.0) & (d["BadFlags_6341"] <= 2)),
            raw_fn=None, is_dynamic=False,
        ),
        dict(
            id="P09_6341_F18_Hybrid35", name="6341-Report F18: D_bps[4.5,20] & BadFlags<=1", category="Prior_6341_Benchmark", target_tier="Tier_30",
            rule_text="4.5 <= D_bps <= 20.0 AND BadFlags_6341 <= 1",
            mask_fn=static(lambda d: (d["D_bps"] >= 4.5) & (d["D_bps"] <= 20.0) & (d["BadFlags_6341"] <= 1)),
            raw_fn=None, is_dynamic=False,
        ),
        dict(
            id="P10_NEG_GannM15_Only", name="[NEG CTRL] Mandatory Gann_M15_Aligned == 1", category="Negative_Control", target_tier="Tier_50",
            rule_text="Gann_M15_Aligned == 1",
            mask_fn=static(lambda d: d["Gann_M15_Aligned"] == 1),
            raw_fn=lambda r: r["Gann_M15_Aligned"] == 1,
            is_dynamic=False,
        ),
        dict(
            id="P11_NEG_UnsignedADX30", name="[NEG CTRL] Direction-Blind M15_ADX <= 30", category="Negative_Control", target_tier="Tier_70",
            rule_text="M15_ADX <= 30.0 (direction-blind)",
            mask_fn=static(lambda d: d["M15_ADX"].fillna(25.0) <= 30.0),
            raw_fn=None, is_dynamic=False,
        ),
        dict(
            id="P12_NEG_DivQuality65", name="[NEG CTRL] Divergence QualityScore >= 65", category="Negative_Control", target_tier="Tier_30",
            rule_text="DC_QualityScore >= 65.0",
            mask_fn=static(lambda d: d["DC_QualityScore"].fillna(0.0) >= 65.0),
            raw_fn=lambda r: r["DC_QualityScore"].fillna(0.0) >= 65.0,
            is_dynamic=False,
        ),

        # --- TOP NEW6 UNIVARIATE RULES ACROSS 70% / 50% / 30% ---
        dict(
            id="U01_70_M30ADXSlope_LE070", name="Univariate 70%: M30_ADXSlope5 <= 0.70", category="Univariate_New6", target_tier="Tier_70",
            rule_text="M30_ADXSlope5 <= 0.70",
            mask_fn=static(lambda d: d["M30_ADXSlope5"].fillna(0.0) <= 0.70),
            raw_fn=None, is_dynamic=False,
        ),
        dict(
            id="U01_50_M30ADXSlope_LE000", name="Univariate 50%: M30_ADXSlope5 <= 0.00", category="Univariate_New6", target_tier="Tier_50",
            rule_text="M30_ADXSlope5 <= 0.00 (non-accelerating M30 ADX)",
            mask_fn=static(lambda d: d["M30_ADXSlope5"].fillna(0.0) <= 0.00),
            raw_fn=None, is_dynamic=False,
        ),
        dict(
            id="U01_30_M30ADXSlope_LEm080", name="Univariate 30%: M30_ADXSlope5 <= -0.80", category="Univariate_New6", target_tier="Tier_30",
            rule_text="M30_ADXSlope5 <= -0.80 (decelerating M30 ADX)",
            mask_fn=static(lambda d: d["M30_ADXSlope5"].fillna(0.0) <= -0.80),
            raw_fn=None, is_dynamic=False,
        ),
        dict(
            id="U02_70_M15ADXAg_LE30", name="Univariate 70%: M15_ADX_AgainstOnly <= 30", category="Univariate_New6", target_tier="Tier_70",
            rule_text="M15_ADX_AgainstOnly <= 30.0 (directional-hostile ADX)",
            mask_fn=static(lambda d: d["M15_ADX_AgainstOnly"].fillna(0.0) <= 30.0),
            raw_fn=None, is_dynamic=False,
        ),
        dict(
            id="U02_50_M15ADXAg_LE25", name="Univariate 50%: M15_ADX_AgainstOnly <= 25", category="Univariate_New6", target_tier="Tier_50",
            rule_text="M15_ADX_AgainstOnly <= 25.0",
            mask_fn=static(lambda d: d["M15_ADX_AgainstOnly"].fillna(0.0) <= 25.0),
            raw_fn=None, is_dynamic=False,
        ),
        dict(
            id="U02_30_M15ADXAg_LE20", name="Univariate 30%: M15_ADX_AgainstOnly <= 20", category="Univariate_New6", target_tier="Tier_30",
            rule_text="M15_ADX_AgainstOnly <= 20.0",
            mask_fn=static(lambda d: d["M15_ADX_AgainstOnly"].fillna(0.0) <= 20.0),
            raw_fn=None, is_dynamic=False,
        ),
        dict(
            id="U03_50_DI_LE4", name="Univariate 50%: DI_AgainstCount <= 4", category="Univariate_New6", target_tier="Tier_50",
            rule_text="DI_AgainstCount <= 4",
            mask_fn=static(lambda d: d["DI_AgainstCount"] <= 4),
            raw_fn=lambda r: r["DI_AgainstCount"] <= 4,
            is_dynamic=False,
        ),
        dict(
            id="U03_30_DI_LE3", name="Univariate 30%: DI_AgainstCount <= 3", category="Univariate_New6", target_tier="Tier_30",
            rule_text="DI_AgainstCount <= 3",
            mask_fn=static(lambda d: d["DI_AgainstCount"] <= 3),
            raw_fn=lambda r: r["DI_AgainstCount"] <= 3,
            is_dynamic=False,
        ),
        dict(
            id="U04_70_M30DIGap_LE14", name="Univariate 70%: M30_DIGap <= 14.0", category="Univariate_New6", target_tier="Tier_70",
            rule_text="M30_DIGap <= 14.0",
            mask_fn=static(lambda d: d["M30_DIGap"].fillna(9.0) <= 14.0),
            raw_fn=None, is_dynamic=False,
        ),
        dict(
            id="U04_50_M30DIGap_LE95", name="Univariate 50%: M30_DIGap <= 9.5", category="Univariate_New6", target_tier="Tier_50",
            rule_text="M30_DIGap <= 9.5",
            mask_fn=static(lambda d: d["M30_DIGap"].fillna(9.0) <= 9.5),
            raw_fn=None, is_dynamic=False,
        ),
        dict(
            id="U04_30_M30DIGap_LE50", name="Univariate 30%: M30_DIGap <= 5.0", category="Univariate_New6", target_tier="Tier_30",
            rule_text="M30_DIGap <= 5.0",
            mask_fn=static(lambda d: d["M30_DIGap"].fillna(9.0) <= 5.0),
            raw_fn=None, is_dynamic=False,
        ),
        dict(
            id="U05_70_M30DIAln_GEm11", name="Univariate 70%: M30_DI_Aligned >= -11.0", category="Univariate_New6", target_tier="Tier_70",
            rule_text="M30_DI_Aligned >= -11.0",
            mask_fn=static(lambda d: d["M30_DI_Aligned"].fillna(0.0) >= -11.0),
            raw_fn=None, is_dynamic=False,
        ),
        dict(
            id="U05_50_M30DIAln_GEm4", name="Univariate 50%: M30_DI_Aligned >= -4.0", category="Univariate_New6", target_tier="Tier_50",
            rule_text="M30_DI_Aligned >= -4.0",
            mask_fn=static(lambda d: d["M30_DI_Aligned"].fillna(0.0) >= -4.0),
            raw_fn=None, is_dynamic=False,
        ),
        dict(
            id="U05_30_M30DIAln_GE2", name="Univariate 30%: M30_DI_Aligned >= +2.0", category="Univariate_New6", target_tier="Tier_30",
            rule_text="M30_DI_Aligned >= +2.0",
            mask_fn=static(lambda d: d["M30_DI_Aligned"].fillna(0.0) >= 2.0),
            raw_fn=None, is_dynamic=False,
        ),
        dict(
            id="U06_70_DCExactPivot", name="Univariate 70%: Exact Multi-Scale Pivot (DC_ExactPivot==1)", category="Univariate_New6", target_tier="Tier_70",
            rule_text="DC_ExactPivotMatch == 1 (exact P1/P2/P3 pivot identity)",
            mask_fn=static(lambda d: d["DC_ExactPivotMatch"] == 1),
            raw_fn=lambda r: r["DC_ExactPivotMatch"] == 1,
            is_dynamic=False,
        ),
        dict(
            id="U06_50_DCScale4", name="Univariate 50%: All-4-Scale Exact Pivot (DC_ExactScaleCount==4)", category="Univariate_New6", target_tier="Tier_50",
            rule_text="DC_ExactScaleCount == 4",
            mask_fn=static(lambda d: d["DC_ExactScaleCount"] == 4),
            raw_fn=lambda r: r["DC_ExactScaleCount"] == 4,
            is_dynamic=False,
        ),
        dict(
            id="U07_70_Dbps_45_20", name="Univariate 70%: 4.5 <= D_bps <= 20.0", category="Univariate_New6", target_tier="Tier_70",
            rule_text="4.5 <= D_bps <= 20.0",
            mask_fn=static(lambda d: (d["D_bps"] >= 4.5) & (d["D_bps"] <= 20.0)),
            raw_fn=lambda r: (r["RawD_bps"] >= 4.5) & (r["RawD_bps"] <= 20.0),
            is_dynamic=False,
        ),
        dict(
            id="U07_50_Dbps_55_18", name="Univariate 50%: 5.5 <= D_bps <= 18.0", category="Univariate_New6", target_tier="Tier_50",
            rule_text="5.5 <= D_bps <= 18.0",
            mask_fn=static(lambda d: (d["D_bps"] >= 5.5) & (d["D_bps"] <= 18.0)),
            raw_fn=lambda r: (r["RawD_bps"] >= 5.5) & (r["RawD_bps"] <= 18.0),
            is_dynamic=False,
        ),
        dict(
            id="U07_30_Dbps_70_16", name="Univariate 30%: 7.0 <= D_bps <= 16.0", category="Univariate_New6", target_tier="Tier_30",
            rule_text="7.0 <= D_bps <= 16.0",
            mask_fn=static(lambda d: (d["D_bps"] >= 7.0) & (d["D_bps"] <= 16.0)),
            raw_fn=lambda r: (r["RawD_bps"] >= 7.0) & (r["RawD_bps"] <= 16.0),
            is_dynamic=False,
        ),
        dict(
            id="U08_Ref_Dbps_Cap22", name="Univariate HighRet: Parabolic Shock Cap D_bps <= 22.0", category="Univariate_New6", target_tier="Ref_HighRet",
            rule_text="D_bps <= 22.0 (blocks extreme parabolic Step-3 stops)",
            mask_fn=static(lambda d: d["D_bps"] <= 22.0),
            raw_fn=lambda r: r["RawD_bps"] <= 22.0,
            is_dynamic=False,
        ),
        dict(
            id="U09_70_H4ATRbps_GE30", name="Univariate 70%: H4_ATR_bps >= 30.0", category="Univariate_New6", target_tier="Tier_70",
            rule_text="H4_ATR_bps >= 30.0",
            mask_fn=static(lambda d: d["H4_ATR_bps"].fillna(40.0) >= 30.0),
            raw_fn=None, is_dynamic=False,
        ),
        dict(
            id="U10_70_M1EMA200Slope", name="Univariate 70%: M1_EMA200Slope5ATR_Dir >= -0.057", category="Univariate_New6", target_tier="Tier_70",
            rule_text="M1_EMA200Slope5ATR_Dir >= -0.057",
            mask_fn=static(lambda d: d["M1_EMA200Slope5ATR_Dir"].fillna(0.0) >= -0.057),
            raw_fn=None, is_dynamic=False,
        ),

        # --- INTERPRETABLE MULTIVARIATE RULES (LOW-DOF, 2-4 ORTHOGONAL MECHANISMS) ---
        # Ref_HighRet (~80-86%)
        dict(
            id="M00_Ref_SurgicalVeto", name="Multivariate HighRet: ShockCap + Extreme Hostile Veto", category="Multivariate_Rule", target_tier="Ref_HighRet",
            rule_text="D_bps <= 22.0 AND NOT (DI_AgainstCount == 6 AND M30_ADXSlope5 > 0.50)",
            mask_fn=static(lambda d: (d["D_bps"] <= 22.0) & ~((d["DI_AgainstCount"] == 6) & (d["M30_ADXSlope5"].fillna(0.0) > 0.50))),
            raw_fn=None, is_dynamic=False,
        ),

        # Tier_70 (~65-76%)
        dict(
            id="M01_70_H5a_ShockCap", name="Multivariate 70%: H5a (DI<=5) + Parabolic Cap (D_bps<=22)", category="Multivariate_Rule", target_tier="Tier_70",
            rule_text="DI_AgainstCount <= 5 AND D_bps <= 22.0",
            mask_fn=static(lambda d: (d["DI_AgainstCount"] <= 5) & (d["D_bps"] <= 22.0)),
            raw_fn=lambda r: (r["DI_AgainstCount"] <= 5) & (r["RawD_bps"] <= 22.0),
            is_dynamic=False,
        ),
        dict(
            id="M02_70_ADXSlope_ADXAg_Cap", name="Multivariate 70%: M30_ADXSlope<=1.2 & M15_ADXAg<=35 & D_bps<=22", category="Multivariate_Rule", target_tier="Tier_70",
            rule_text="M30_ADXSlope5 <= 1.20 AND M15_ADX_AgainstOnly <= 35.0 AND D_bps <= 22.0",
            mask_fn=static(lambda d: (d["M30_ADXSlope5"].fillna(0.0) <= 1.20) & (d["M15_ADX_AgainstOnly"].fillna(0.0) <= 35.0) & (d["D_bps"] <= 22.0)),
            raw_fn=None, is_dynamic=False,
        ),
        dict(
            id="M03_70_DI_ADXSlope_Cap", name="Multivariate 70%: No(DI==6 & ADXSlope>0) & ADXSlope<=1.5 & D_bps<=22", category="Multivariate_Rule", target_tier="Tier_70",
            rule_text="NOT (DI_AgainstCount == 6 AND M30_ADXSlope5 > 0.0) AND M30_ADXSlope5 <= 1.50 AND D_bps <= 22.0",
            mask_fn=static(lambda d: ~((d["DI_AgainstCount"] == 6) & (d["M30_ADXSlope5"].fillna(0.0) > 0.0)) & (d["M30_ADXSlope5"].fillna(0.0) <= 1.50) & (d["D_bps"] <= 22.0)),
            raw_fn=None, is_dynamic=False,
        ),
        dict(
            id="M04_70_3Mech_HostileBand", name="Multivariate 70%: 3-Mech (ADXSlope<=1.3 & ADXAg<=36 & D_bps[3.5,22])", category="Multivariate_Rule", target_tier="Tier_70",
            rule_text="M30_ADXSlope5 <= 1.30 AND M15_ADX_AgainstOnly <= 36.0 AND 3.5 <= D_bps <= 22.0",
            mask_fn=static(lambda d: (d["M30_ADXSlope5"].fillna(0.0) <= 1.30) & (d["M15_ADX_AgainstOnly"].fillna(0.0) <= 36.0) & (d["D_bps"] >= 3.5) & (d["D_bps"] <= 22.0)),
            raw_fn=None, is_dynamic=False,
        ),
        dict(
            id="M05_70_DI_Or_Decel_Pivot", name="Multivariate 70%: DI<=5 & (ExactPivot OR ADXSlope<=0) & D_bps<=22", category="Multivariate_Rule", target_tier="Tier_70",
            rule_text="DI_AgainstCount <= 5 AND (DC_ExactPivotMatch == 1 OR M30_ADXSlope5 <= 0.0) AND D_bps <= 22.0",
            mask_fn=static(lambda d: (d["DI_AgainstCount"] <= 5) & ((d["DC_ExactPivotMatch"] == 1) | (d["M30_ADXSlope5"].fillna(0.0) <= 0.0)) & (d["D_bps"] <= 22.0)),
            raw_fn=None, is_dynamic=False,
        ),
        dict(
            id="M06_70_ADXAg_M30DIGap_Cap", name="Multivariate 70%: M15_ADXAg<=33 & M30_DIGap<=18 & D_bps<=22", category="Multivariate_Rule", target_tier="Tier_70",
            rule_text="M15_ADX_AgainstOnly <= 33.0 AND M30_DIGap <= 18.0 AND D_bps <= 22.0",
            mask_fn=static(lambda d: (d["M15_ADX_AgainstOnly"].fillna(0.0) <= 33.0) & (d["M30_DIGap"].fillna(9.0) <= 18.0) & (d["D_bps"] <= 22.0)),
            raw_fn=None, is_dynamic=False,
        ),
        dict(
            id="M07_70_Rank4_ZeroWt", name="Multivariate 70%: Zero-Weight 4-Mech Rank Composite", category="Multivariate_Rank", target_tier="Tier_70",
            rule_text="Equal-weight rank of [M30_ADXSlope5, M15_ADX_AgainstOnly, DI_SumAgainstMag_HTF, -DC_ExactScaleCount] <= Q70(train)",
            mask_fn=rank_fn(rank4_spec, 0.70, cap_dbps=None),
            raw_fn=None, is_dynamic=True,
        ),
        dict(
            id="M08_70_Rank5_ScaleCap", name="Multivariate 70%: Zero-Weight 5-Mech Rank + D_bps<=22", category="Multivariate_Rank", target_tier="Tier_70",
            rule_text="D_bps<=22 AND Equal-weight rank of [M30_ADXSlope5, M15_ADX_AgainstOnly, M30_DIGap, -M1_EMA200Slope, -H4_ATR_bps] <= Q70(train)",
            mask_fn=rank_fn(rank5_spec, 0.70, cap_dbps=22.0),
            raw_fn=None, is_dynamic=True,
        ),

        # Tier_50 (~45-58%)
        dict(
            id="M11_50_H5a_ADXSlope070", name="Multivariate 50%: H5a (DI<=5) + M30_ADXSlope<=0.70 + D_bps<=22", category="Multivariate_Rule", target_tier="Tier_50",
            rule_text="DI_AgainstCount <= 5 AND M30_ADXSlope5 <= 0.70 AND D_bps <= 22.0",
            mask_fn=static(lambda d: (d["DI_AgainstCount"] <= 5) & (d["M30_ADXSlope5"].fillna(0.0) <= 0.70) & (d["D_bps"] <= 22.0)),
            raw_fn=None, is_dynamic=False,
        ),
        dict(
            id="M12_50_H5a_M15ADXAg32", name="Multivariate 50%: H5a (DI<=5) + M15_ADXAg<=32 + D_bps<=22", category="Multivariate_Rule", target_tier="Tier_50",
            rule_text="DI_AgainstCount <= 5 AND M15_ADX_AgainstOnly <= 32.0 AND D_bps <= 22.0",
            mask_fn=static(lambda d: (d["DI_AgainstCount"] <= 5) & (d["M15_ADX_AgainstOnly"].fillna(0.0) <= 32.0) & (d["D_bps"] <= 22.0)),
            raw_fn=None, is_dynamic=False,
        ),
        dict(
            id="M13_50_H5a_ExactPivot", name="Multivariate 50%: H5a (DI<=5) + ExactPivot + D_bps<=22", category="Multivariate_Rule", target_tier="Tier_50",
            rule_text="DI_AgainstCount <= 5 AND DC_ExactPivotMatch == 1 AND D_bps <= 22.0",
            mask_fn=static(lambda d: (d["DI_AgainstCount"] <= 5) & (d["DC_ExactPivotMatch"] == 1) & (d["D_bps"] <= 22.0)),
            raw_fn=lambda r: (r["DI_AgainstCount"] <= 5) & (r["DC_ExactPivotMatch"] == 1) & (r["RawD_bps"] <= 22.0),
            is_dynamic=False,
        ),
        dict(
            id="M14_50_ADXSlope05_ADXAg30", name="Multivariate 50%: M30_ADXSlope<=0.50 & M15_ADXAg<=30 & D_bps<=22", category="Multivariate_Rule", target_tier="Tier_50",
            rule_text="M30_ADXSlope5 <= 0.50 AND M15_ADX_AgainstOnly <= 30.0 AND D_bps <= 22.0",
            mask_fn=static(lambda d: (d["M30_ADXSlope5"].fillna(0.0) <= 0.50) & (d["M15_ADX_AgainstOnly"].fillna(0.0) <= 30.0) & (d["D_bps"] <= 22.0)),
            raw_fn=None, is_dynamic=False,
        ),
        dict(
            id="M15_50_3Mech_Core50", name="Multivariate 50%: 3-Mech (ADXSlope<=0.70 & ADXAg<=32 & D_bps[4.2,20])", category="Multivariate_Rule", target_tier="Tier_50",
            rule_text="M30_ADXSlope5 <= 0.70 AND M15_ADX_AgainstOnly <= 32.0 AND 4.2 <= D_bps <= 20.0",
            mask_fn=static(lambda d: (d["M30_ADXSlope5"].fillna(0.0) <= 0.70) & (d["M15_ADX_AgainstOnly"].fillna(0.0) <= 32.0) & (d["D_bps"] >= 4.2) & (d["D_bps"] <= 20.0)),
            raw_fn=None, is_dynamic=False,
        ),
        dict(
            id="M16_50_ADXSlope05_DIGap14", name="Multivariate 50%: M30_ADXSlope<=0.50 & M30_DIGap<=14 & D_bps<=22", category="Multivariate_Rule", target_tier="Tier_50",
            rule_text="M30_ADXSlope5 <= 0.50 AND M30_DIGap <= 14.0 AND D_bps <= 22.0",
            mask_fn=static(lambda d: (d["M30_ADXSlope5"].fillna(0.0) <= 0.50) & (d["M30_DIGap"].fillna(9.0) <= 14.0) & (d["D_bps"] <= 22.0)),
            raw_fn=None, is_dynamic=False,
        ),
        dict(
            id="M17_50_Rank4_ZeroWt", name="Multivariate 50%: Zero-Weight 4-Mech Rank Composite", category="Multivariate_Rank", target_tier="Tier_50",
            rule_text="Equal-weight rank of [M30_ADXSlope5, M15_ADX_AgainstOnly, DI_SumAgainstMag_HTF, -DC_ExactScaleCount] <= Q50(train)",
            mask_fn=rank_fn(rank4_spec, 0.50, cap_dbps=None),
            raw_fn=None, is_dynamic=True,
        ),
        dict(
            id="M18_50_Rank5_ScaleCap", name="Multivariate 50%: Zero-Weight 5-Mech Rank + D_bps<=22", category="Multivariate_Rank", target_tier="Tier_50",
            rule_text="D_bps<=22 AND Equal-weight rank of [M30_ADXSlope5, M15_ADX_AgainstOnly, M30_DIGap, -M1_EMA200Slope, -H4_ATR_bps] <= Q50(train)",
            mask_fn=rank_fn(rank5_spec, 0.50, cap_dbps=22.0),
            raw_fn=None, is_dynamic=True,
        ),

        # Tier_30 (~25-38%)
        dict(
            id="M21_30_H5a_ADXSlope0_ADXAg30", name="Multivariate 30%: H5a + ADXSlope<=0 & M15_ADXAg<=30 & D_bps<=20", category="Multivariate_Rule", target_tier="Tier_30",
            rule_text="DI_AgainstCount <= 5 AND M30_ADXSlope5 <= 0.00 AND M15_ADX_AgainstOnly <= 30.0 AND D_bps <= 20.0",
            mask_fn=static(lambda d: (d["DI_AgainstCount"] <= 5) & (d["M30_ADXSlope5"].fillna(0.0) <= 0.00) & (d["M15_ADX_AgainstOnly"].fillna(0.0) <= 30.0) & (d["D_bps"] <= 20.0)),
            raw_fn=None, is_dynamic=False,
        ),
        dict(
            id="M22_30_H5a_ADXSlope03_Pivot", name="Multivariate 30%: H5a + ADXSlope<=0.30 + ExactPivot + D_bps[4,20]", category="Multivariate_Rule", target_tier="Tier_30",
            rule_text="DI_AgainstCount <= 5 AND M30_ADXSlope5 <= 0.30 AND DC_ExactPivotMatch == 1 AND 4.0 <= D_bps <= 20.0",
            mask_fn=static(lambda d: (d["DI_AgainstCount"] <= 5) & (d["M30_ADXSlope5"].fillna(0.0) <= 0.30) & (d["DC_ExactPivotMatch"] == 1) & (d["D_bps"] >= 4.0) & (d["D_bps"] <= 20.0)),
            raw_fn=None, is_dynamic=False,
        ),
        dict(
            id="M23_30_DI4_ADXSlope05", name="Multivariate 30%: DI<=4 + M30_ADXSlope<=0.50 + D_bps<=20", category="Multivariate_Rule", target_tier="Tier_30",
            rule_text="DI_AgainstCount <= 4 AND M30_ADXSlope5 <= 0.50 AND D_bps <= 20.0",
            mask_fn=static(lambda d: (d["DI_AgainstCount"] <= 4) & (d["M30_ADXSlope5"].fillna(0.0) <= 0.50) & (d["D_bps"] <= 20.0)),
            raw_fn=None, is_dynamic=False,
        ),
        dict(
            id="M24_30_3Mech_Strict30", name="Multivariate 30%: 3-Mech (ADXSlope<=0 & ADXAg<=26 & D_bps[4.5,20])", category="Multivariate_Rule", target_tier="Tier_30",
            rule_text="M30_ADXSlope5 <= 0.00 AND M15_ADX_AgainstOnly <= 26.0 AND 4.5 <= D_bps <= 20.0",
            mask_fn=static(lambda d: (d["M30_ADXSlope5"].fillna(0.0) <= 0.00) & (d["M15_ADX_AgainstOnly"].fillna(0.0) <= 26.0) & (d["D_bps"] >= 4.5) & (d["D_bps"] <= 20.0)),
            raw_fn=None, is_dynamic=False,
        ),
        dict(
            id="M25_30_ADXSlope0_DIGap12_Band", name="Multivariate 30%: ADXSlope<=0 & M30_DIGap<=12 & D_bps[4.5,20]", category="Multivariate_Rule", target_tier="Tier_30",
            rule_text="M30_ADXSlope5 <= 0.00 AND M30_DIGap <= 12.0 AND 4.5 <= D_bps <= 20.0",
            mask_fn=static(lambda d: (d["M30_ADXSlope5"].fillna(0.0) <= 0.00) & (d["M30_DIGap"].fillna(9.0) <= 12.0) & (d["D_bps"] >= 4.5) & (d["D_bps"] <= 20.0)),
            raw_fn=None, is_dynamic=False,
        ),
        dict(
            id="M26_30_Rank4_ZeroWt", name="Multivariate 30%: Zero-Weight 4-Mech Rank Composite", category="Multivariate_Rank", target_tier="Tier_30",
            rule_text="Equal-weight rank of [M30_ADXSlope5, M15_ADX_AgainstOnly, DI_SumAgainstMag_HTF, -DC_ExactScaleCount] <= Q30(train)",
            mask_fn=rank_fn(rank4_spec, 0.30, cap_dbps=None),
            raw_fn=None, is_dynamic=True,
        ),
        dict(
            id="M27_30_Rank5_ScaleCap", name="Multivariate 30%: Zero-Weight 5-Mech Rank + D_bps<=22", category="Multivariate_Rank", target_tier="Tier_30",
            rule_text="D_bps<=22 AND Equal-weight rank of [M30_ADXSlope5, M15_ADX_AgainstOnly, M30_DIGap, -M1_EMA200Slope, -H4_ATR_bps] <= Q30(train)",
            mask_fn=rank_fn(rank5_spec, 0.30, cap_dbps=22.0),
            raw_fn=None, is_dynamic=True,
        ),

        # --- REGULARIZED OUT-OF-SAMPLE STATISTICAL/ML MODELS (30%, 50%, 70%) ---
        dict(id="ML01_70_Logit_BadTail", name="OOS L2 Logit (BadTail) @70%", category="Multivariate_ML_OOS", target_tier="Tier_70",
             rule_text="L2 LogisticRegression(C=0.15) on 16 clean domain features -> Y_BadTail <= Q70(train)",
             mask_fn=ml_fn("logit_badtail", 0.70), raw_fn=None, is_dynamic=True),
        dict(id="ML01_50_Logit_BadTail", name="OOS L2 Logit (BadTail) @50%", category="Multivariate_ML_OOS", target_tier="Tier_50",
             rule_text="L2 LogisticRegression(C=0.15) on 16 clean domain features -> Y_BadTail <= Q50(train)",
             mask_fn=ml_fn("logit_badtail", 0.50), raw_fn=None, is_dynamic=True),
        dict(id="ML01_30_Logit_BadTail", name="OOS L2 Logit (BadTail) @30%", category="Multivariate_ML_OOS", target_tier="Tier_30",
             rule_text="L2 LogisticRegression(C=0.15) on 16 clean domain features -> Y_BadTail <= Q30(train)",
             mask_fn=ml_fn("logit_badtail", 0.30), raw_fn=None, is_dynamic=True),

        dict(id="ML02_70_Logit_StopS5", name="OOS L2 Logit (Stop|Step5) @70%", category="Multivariate_ML_OOS", target_tier="Tier_70",
             rule_text="L2 LogisticRegression(C=0.10) on 16 clean domain features -> (Stop|Step5) <= Q70(train)",
             mask_fn=ml_fn("logit_stops5", 0.70), raw_fn=None, is_dynamic=True),
        dict(id="ML02_50_Logit_StopS5", name="OOS L2 Logit (Stop|Step5) @50%", category="Multivariate_ML_OOS", target_tier="Tier_50",
             rule_text="L2 LogisticRegression(C=0.10) on 16 clean domain features -> (Stop|Step5) <= Q50(train)",
             mask_fn=ml_fn("logit_stops5", 0.50), raw_fn=None, is_dynamic=True),
        dict(id="ML02_30_Logit_StopS5", name="OOS L2 Logit (Stop|Step5) @30%", category="Multivariate_ML_OOS", target_tier="Tier_30",
             rule_text="L2 LogisticRegression(C=0.10) on 16 clean domain features -> (Stop|Step5) <= Q30(train)",
             mask_fn=ml_fn("logit_stops5", 0.30), raw_fn=None, is_dynamic=True),

        dict(id="ML03_70_Ridge_Ordinal", name="OOS L2 Ridge (Ordinal Risk) @70%", category="Multivariate_ML_OOS", target_tier="Tier_70",
             rule_text="Ridge(alpha=150) on 16 clean domain features -> Y_RiskOrdinal <= Q70(train)",
             mask_fn=ml_fn("ridge_ordinal", 0.70), raw_fn=None, is_dynamic=True),
        dict(id="ML03_50_Ridge_Ordinal", name="OOS L2 Ridge (Ordinal Risk) @50%", category="Multivariate_ML_OOS", target_tier="Tier_50",
             rule_text="Ridge(alpha=150) on 16 clean domain features -> Y_RiskOrdinal <= Q50(train)",
             mask_fn=ml_fn("ridge_ordinal", 0.50), raw_fn=None, is_dynamic=True),
        dict(id="ML03_30_Ridge_Ordinal", name="OOS L2 Ridge (Ordinal Risk) @30%", category="Multivariate_ML_OOS", target_tier="Tier_30",
             rule_text="Ridge(alpha=150) on 16 clean domain features -> Y_RiskOrdinal <= Q30(train)",
             mask_fn=ml_fn("ridge_ordinal", 0.30), raw_fn=None, is_dynamic=True),

        dict(id="ML04_70_ShallowGBT", name="OOS Shallow GBT (BadTail) @70%", category="Multivariate_ML_OOS", target_tier="Tier_70",
             rule_text="GBT(depth=2, trees=40, min_leaf>=50) on 16 clean features -> Y_BadTail <= Q70(train)",
             mask_fn=ml_fn("shallow_gbt", 0.70), raw_fn=None, is_dynamic=True),
        dict(id="ML04_50_ShallowGBT", name="OOS Shallow GBT (BadTail) @50%", category="Multivariate_ML_OOS", target_tier="Tier_50",
             rule_text="GBT(depth=2, trees=40, min_leaf>=50) on 16 clean features -> Y_BadTail <= Q50(train)",
             mask_fn=ml_fn("shallow_gbt", 0.50), raw_fn=None, is_dynamic=True),
        dict(id="ML04_30_ShallowGBT", name="OOS Shallow GBT (BadTail) @30%", category="Multivariate_ML_OOS", target_tier="Tier_30",
             rule_text="GBT(depth=2, trees=40, min_leaf>=50) on 16 clean features -> Y_BadTail <= Q30(train)",
             mask_fn=ml_fn("shallow_gbt", 0.30), raw_fn=None, is_dynamic=True),
    ]
    return cands


def run_perturbation_audit(comp: pd.DataFrame) -> pd.DataFrame:
    """Test +-10% and +-15% threshold perturbations on key rule-based continuous candidates."""
    base_n = len(comp)
    base_tp = int(comp["Y_TP"].sum())
    base_clean = int(((comp["Y_Stop"] == 0) & (comp["Y_Step4Plus"] == 0)).sum())
    b2 = comp[comp["SourceBatch"] == "B2"]
    b2_tp = int(b2["Y_TP"].sum())
    b2_clean = int(((b2["Y_Stop"] == 0) & (b2["Y_Step4Plus"] == 0)).sum())

    pert_specs = [
        ("M01_70_H5a_ShockCap", "D_bps_cap", [18.0, 20.0, 22.0, 24.0, 26.0],
         lambda d, v: (d["DI_AgainstCount"] <= 5) & (d["D_bps"] <= v)),
        ("M02_70_ADXSlope_ADXAg_Cap", "Scale_Mult", [0.85, 0.90, 1.00, 1.10, 1.15],
         lambda d, v: (d["M30_ADXSlope5"].fillna(0.0) <= 1.20 * v) & (d["M15_ADX_AgainstOnly"].fillna(0.0) <= 35.0 * v) & (d["D_bps"] <= 22.0 * v)),
        ("M03_70_DI_ADXSlope_Cap", "ADXSlope_Cap", [1.20, 1.35, 1.50, 1.65, 1.80],
         lambda d, v: ~((d["DI_AgainstCount"] == 6) & (d["M30_ADXSlope5"].fillna(0.0) > 0.0)) & (d["M30_ADXSlope5"].fillna(0.0) <= v) & (d["D_bps"] <= 22.0)),
        ("M11_50_H5a_ADXSlope070", "ADXSlope_Thr", [0.50, 0.60, 0.70, 0.80, 0.90],
         lambda d, v: (d["DI_AgainstCount"] <= 5) & (d["M30_ADXSlope5"].fillna(0.0) <= v) & (d["D_bps"] <= 22.0)),
        ("M14_50_ADXSlope05_ADXAg30", "Scale_Mult", [0.85, 0.90, 1.00, 1.10, 1.15],
         lambda d, v: (d["M30_ADXSlope5"].fillna(0.0) <= 0.50 * v) & (d["M15_ADX_AgainstOnly"].fillna(0.0) <= 30.0 * v) & (d["D_bps"] <= 22.0)),
        ("M15_50_3Mech_Core50", "Scale_Mult", [0.85, 0.90, 1.00, 1.10, 1.15],
         lambda d, v: (d["M30_ADXSlope5"].fillna(0.0) <= 0.70 * v) & (d["M15_ADX_AgainstOnly"].fillna(0.0) <= 32.0 * v) & (d["D_bps"] >= 4.2 / v) & (d["D_bps"] <= 20.0 * v)),
        ("M21_30_H5a_ADXSlope0_ADXAg30", "ADXSlope_Shift", [-0.20, -0.10, 0.00, 0.10, 0.20],
         lambda d, v: (d["DI_AgainstCount"] <= 5) & (d["M30_ADXSlope5"].fillna(0.0) <= v) & (d["M15_ADX_AgainstOnly"].fillna(0.0) <= 30.0) & (d["D_bps"] <= 20.0)),
        ("M24_30_3Mech_Strict30", "ADXAg_Thr", [22.0, 24.0, 26.0, 28.0, 30.0],
         lambda d, v: (d["M30_ADXSlope5"].fillna(0.0) <= 0.00) & (d["M15_ADX_AgainstOnly"].fillna(0.0) <= v) & (d["D_bps"] >= 4.5) & (d["D_bps"] <= 20.0)),
        ("U01_70_M30ADXSlope_LE070", "ADXSlope_Thr", [0.50, 0.60, 0.70, 0.80, 0.90],
         lambda d, v: d["M30_ADXSlope5"].fillna(0.0) <= v),
        ("U02_70_M15ADXAg_LE30", "ADXAg_Thr", [26.0, 28.0, 30.0, 32.0, 34.0],
         lambda d, v: d["M15_ADX_AgainstOnly"].fillna(0.0) <= v),
    ]
    rows = []
    for cid, pname, vals, fn in pert_specs:
        for v in vals:
            m = np.asarray(fn(comp, v), dtype=bool)
            mf = subset_metrics(comp, m, base_n, base_tp, base_clean)
            mb2 = subset_metrics(b2, m[comp["SourceBatch"].to_numpy() == "B2"], len(b2), b2_tp, b2_clean)
            rows.append({
                "FilterID": cid, "Param": pname, "Value": v,
                "Full_Ret_Pct": mf["Ret_Pct"], "Full_Stops": mf["Stops"], "Full_StopRate_Pct": mf["StopRate_Pct"],
                "Full_Step4P_Pct": mf["Step4Plus_Pct"], "Full_Step5_Pct": mf["Step5_Pct"],
                "Full_Net_USD": mf["Net_USD"], "Full_PF": mf["PF"], "Full_MaxDD_USD": mf["MaxDD_USD"],
                "B2_OOS_StopRate_Pct": mb2["StopRate_Pct"], "B2_OOS_Net_USD": mb2["Net_USD"], "B2_OOS_PF": mb2["PF"],
            })
    pdf = pd.DataFrame(rows)
    pdf.to_csv(RES_DIR / "03d_threshold_perturbation_sensitivity.csv", index=False)
    return pdf


def main() -> None:
    print("[03] Loading reconstructed New6 masters ...")
    raw_df = pd.read_pickle(TMP_ROOT / "master_raw_7637.pkl")
    setup_df = pd.read_pickle(TMP_ROOT / "master_setups_2152.pkl")
    comp = setup_df[setup_df["IsCompleted"] == 1].copy().reset_index(drop=True)
    comp["Y_BadTail"] = ((comp["Y_Stop"] == 1) | (comp["Y_Step4Plus"] == 1)).astype(int)
    comp["CloseTime_ns"] = comp["CloseTime_dt"].astype("int64")
    comp = add_model_transforms(comp)

    # Part 1: Exhaustive 3-tier univariate screening
    uni_df = run_part1_univariate_screening(comp)
    print(f"[03-Part1] Completed {len(uni_df)} univariate feature x tier evaluations.")

    # Part 2: Full evaluation of Candidate Library with Purged WF, B1->B2 OOS, Era/Holdout, LOYO & Centered MBB!
    cands = build_candidate_library()
    print(f"\n[03-Part2] Evaluating {len(cands)} candidates with Purged WF (2018-2026) + Centered MBB (L=6 & L=12, B=5,000) ...")

    b1_mask_all = (comp["SourceBatch"] == "B1").to_numpy()
    b2_mask_all = (comp["SourceBatch"] == "B2").to_numpy()
    b1 = comp.loc[b1_mask_all]
    b2 = comp.loc[b2_mask_all]
    dev_mask_all = (comp["EntryYear"] <= 2025).to_numpy()
    h26_mask_all = (comp["EntryYear"] == 2026).to_numpy()
    dev_df = comp.loc[dev_mask_all]
    h26_df = comp.loc[h26_mask_all]

    wf_base_mask = comp["EntryYear"].isin(WF_YEARS).to_numpy()
    wf_base = comp.loc[wf_base_mask]

    base_n = len(comp)
    base_tp = int(comp["Y_TP"].sum())
    base_clean = int(((comp["Y_Stop"] == 0) & (comp["Y_Step4Plus"] == 0)).sum())

    # Precompute MBB indices ONCE for paired comparisons (Full N=2151 AND OOS WF N=1605!)
    boot_full_L6 = precompute_mbb_indices(len(comp), block_len=6, n_boot=5000, seed=SEED)
    boot_full_L12 = precompute_mbb_indices(len(comp), block_len=12, n_boot=5000, seed=SEED + 1)
    boot_wf_L6 = precompute_mbb_indices(len(wf_base), block_len=6, n_boot=5000, seed=SEED + 2)

    y_stop_full = comp["Y_Stop"].to_numpy(dtype=float)
    y_s4_full = comp["Y_Step4Plus"].to_numpy(dtype=float)
    y_s5_full = comp["Y_Step5"].to_numpy(dtype=float)
    prof_full = comp["FinalProfit"].to_numpy(dtype=float)

    y_stop_wf = wf_base["Y_Stop"].to_numpy(dtype=float)
    y_s4_wf = wf_base["Y_Step4Plus"].to_numpy(dtype=float)
    y_s5_wf = wf_base["Y_Step5"].to_numpy(dtype=float)
    prof_wf = wf_base["FinalProfit"].to_numpy(dtype=float)

    # Era baselines
    eras = ["Era1_2014_2018", "Era2_2019_2022", "Era3_2023_2025", "Holdout_2026"]
    era_ctrl_exp = {e: float(comp.loc[comp["Era"] == e, "FinalProfit"].mean()) for e in eras}
    era_ctrl_sr = {e: 100.0 * float(comp.loc[comp["Era"] == e, "Y_Stop"].mean()) for e in eras}
    years_all = sorted(comp["EntryYear"].unique())
    ctrl_exp_full = float(comp["FinalProfit"].mean())
    ctrl_wf_exp = float(wf_base["FinalProfit"].mean())

    cand_rows = []
    wf_fold_rows = []

    for c in cands:
        cid = c["id"]
        fn = c["mask_fn"]

        # For full-period evaluation:
        #   - Static rules apply directly to comp
        #   - Dynamic rules (Rank/ML) train strictly on B1 for B2 OOS; for Full we report BOTH B1->B2 AND Purged WF OOS!
        #     Specifically, for dynamic rules, full_mask uses B1-fit mask on B1+B2 (noting B1 is IS, B2 is pure OOS),
        #     while wf_mask is 100% pure OOS across all 9 years 2018..2026!
        full_mask = fn(b1, comp)
        wf_mask, total_purged, fold_details = run_purged_wf_mask(comp, fn)
        wf_sub_mask = wf_mask[wf_base_mask]

        for fd in fold_details:
            wf_fold_rows.append({"FilterID": cid, **fd})

        # Metrics across all scopes
        mf = subset_metrics(comp, full_mask, base_n, base_tp, base_clean)
        mb1 = subset_metrics(b1, full_mask[b1_mask_all], len(b1), int(b1["Y_TP"].sum()), int(((b1["Y_Stop"] == 0) & (b1["Y_Step4Plus"] == 0)).sum()))
        mb2 = subset_metrics(b2, full_mask[b2_mask_all], len(b2), int(b2["Y_TP"].sum()), int(((b2["Y_Stop"] == 0) & (b2["Y_Step4Plus"] == 0)).sum()))
        mdev = subset_metrics(dev_df, full_mask[dev_mask_all], len(dev_df), int(dev_df["Y_TP"].sum()), int(((dev_df["Y_Stop"] == 0) & (dev_df["Y_Step4Plus"] == 0)).sum()))
        mh26 = subset_metrics(h26_df, full_mask[h26_mask_all], len(h26_df), int(h26_df["Y_TP"].sum()), int(((h26_df["Y_Stop"] == 0) & (h26_df["Y_Step4Plus"] == 0)).sum()))
        mwf = subset_metrics(wf_base, wf_sub_mask, len(wf_base), int(wf_base["Y_TP"].sum()), int(((wf_base["Y_Stop"] == 0) & (wf_base["Y_Step4Plus"] == 0)).sum()))

        # Era stability (how many of 4 eras beat control on Expectancy & StopRate)
        eras_beat_exp = 0
        eras_beat_sr = 0
        era_nets = {}
        for e in eras:
            em = (comp["Era"] == e).to_numpy()
            sub_e = comp.loc[em & full_mask]
            era_nets[e] = round(float(sub_e["FinalProfit"].sum()), 2) if len(sub_e) else 0.0
            if len(sub_e) > 0:
                if float(sub_e["FinalProfit"].mean()) > era_ctrl_exp[e]:
                    eras_beat_exp += 1
                if 100.0 * float(sub_e["Y_Stop"].mean()) <= era_ctrl_sr[e]:
                    eras_beat_sr += 1

        # Leave-One-Year-Out (LOYO) stability (13 folds)
        loyo_pos_net = 0
        loyo_beat_ctrl_exp = 0
        for yr in years_all:
            ym = (comp["EntryYear"] != yr).to_numpy()
            sub_y = comp.loc[ym & full_mask]
            ctrl_y = comp.loc[ym]
            if len(sub_y) > 0:
                if float(sub_y["FinalProfit"].sum()) > 0:
                    loyo_pos_net += 1
                if float(sub_y["FinalProfit"].mean()) > float(ctrl_y["FinalProfit"].mean()):
                    loyo_beat_ctrl_exp += 1

        # Centered MBB Tests: Full (L=6 & L=12) AND Pure OOS Walk-Forward (L=6)!
        mbb6 = centered_mbb_paired_test(full_mask, y_stop_full, y_s4_full, y_s5_full, prof_full, boot_full_L6)
        mbb12 = centered_mbb_paired_test(full_mask, y_stop_full, y_s4_full, y_s5_full, prof_full, boot_full_L12)
        mbb_wf = centered_mbb_paired_test(wf_sub_mask, y_stop_wf, y_s4_wf, y_s5_wf, prof_wf, boot_wf_L6)

        # Exact Fisher tests (Kept vs Removed) on Full AND Pure OOS WF!
        or_st, p_f_st = fisher_kept_vs_removed(full_mask, comp["Y_Stop"].to_numpy())
        or_s4, p_f_s4 = fisher_kept_vs_removed(full_mask, comp["Y_Step4Plus"].to_numpy())
        or_s5, p_f_s5 = fisher_kept_vs_removed(full_mask, comp["Y_Step5"].to_numpy())
        _, p_wf_st = fisher_kept_vs_removed(wf_sub_mask, wf_base["Y_Stop"].to_numpy())
        _, p_wf_s4 = fisher_kept_vs_removed(wf_sub_mask, wf_base["Y_Step4Plus"].to_numpy())
        _, p_wf_s5 = fisher_kept_vs_removed(wf_sub_mask, wf_base["Y_Step5"].to_numpy())

        # Raw 7,637 signal-level retention (when all features are logged for all 7,637 raw signals)
        if c["raw_fn"] is not None:
            rmask = np.asarray(c["raw_fn"](raw_df), dtype=bool)
            raw_kept = int(rmask.sum())
            raw_rem = int(len(raw_df) - raw_kept)
            raw_ret_pct = round(100.0 * raw_kept / len(raw_df), 2)
        else:
            raw_kept, raw_rem, raw_ret_pct = np.nan, np.nan, np.nan

        # Concurrency-freed signal exposure audit
        conc_exposed = compute_concurrency_freed_exposure(comp, raw_df, full_mask)

        wf_yrs_beat_exp = sum(1 for x in fold_details if x["BeatCtrl_Exp"])
        wf_yrs_beat_sr = sum(1 for x in fold_details if x["BeatOrTie_SR"])

        cand_rows.append({
            "FilterID": cid,
            "FilterName": c["name"],
            "Category": c["category"],
            "TargetTier": c["target_tier"],
            "IsDynamicModel": c["is_dynamic"],
            "RuleText": c["rule_text"],
            # Raw 7,637 signal retention (when logged)
            "Raw7637_Kept": raw_kept,
            "Raw7637_Removed": raw_rem,
            "Raw7637_Ret_Pct": raw_ret_pct,
            # Full 2,151 completed setup metrics
            "Full_Kept": mf["N_Kept"],
            "Full_Removed": mf["N_Removed"],
            "Full_Ret_Pct": mf["Ret_Pct"],
            "Full_TP_Kept": mf["TP_Kept"],
            "Full_TP_Ret_Pct": mf["TP_Ret_Pct"],
            "Full_CleanTP_Ret_Pct": mf["CleanTP_Ret_Pct"],
            "Full_Stops": mf["Stops"],
            "Full_Stops_Removed": int(25 - mf["Stops"]),
            "Full_StopRate_Pct": mf["StopRate_Pct"],
            "Full_Step4Exact": mf["Step4Exact"],
            "Full_Step4Exact_Pct": mf["Step4Exact_Pct"],
            "Full_Step4Plus": mf["Step4Plus"],
            "Full_Step4Plus_Pct": mf["Step4Plus_Pct"],
            "Full_Step5": mf["Step5"],
            "Full_Step5_Pct": mf["Step5_Pct"],
            "Full_GP_USD": mf["GP_USD"],
            "Full_GL_USD": mf["GL_USD"],
            "Full_Net_USD": mf["Net_USD"],
            "Full_PF": mf["PF"],
            "Full_Exp_USD": mf["Exp_USD"],
            "Full_MaxDD_USD": mf["MaxDD_USD"],
            "Full_Ret_to_MaxDD": mf["Ret_to_MaxDD"],
            "Full_ExTop10_Net_USD": mf["ExTop10_Net_USD"],
            "Full_BUY_Pct": mf["BUY_Pct"],
            "Dir_Imbal_pp": round(abs(mf["BUY_Pct"] - 50.0), 2) if np.isfinite(mf["BUY_Pct"]) else np.nan,
            "Conc_Bypassed_Exposed": conc_exposed,
            # B1 vs B2 Natural OOS
            "B1_Kept": mb1["N_Kept"], "B1_Ret_Pct": mb1["Ret_Pct"], "B1_Stops": mb1["Stops"],
            "B1_StopRate_Pct": mb1["StopRate_Pct"], "B1_Step4P_Pct": mb1["Step4Plus_Pct"], "B1_Step5_Pct": mb1["Step5_Pct"],
            "B1_Net_USD": mb1["Net_USD"], "B1_PF": mb1["PF"], "B1_Exp_USD": mb1["Exp_USD"], "B1_MaxDD_USD": mb1["MaxDD_USD"],
            "B2_OOS_Kept": mb2["N_Kept"], "B2_OOS_Ret_Pct": mb2["Ret_Pct"], "B2_OOS_Stops": mb2["Stops"],
            "B2_OOS_StopRate_Pct": mb2["StopRate_Pct"], "B2_OOS_Step4P_Pct": mb2["Step4Plus_Pct"], "B2_OOS_Step5_Pct": mb2["Step5_Pct"],
            "B2_OOS_Net_USD": mb2["Net_USD"], "B2_OOS_PF": mb2["PF"], "B2_OOS_Exp_USD": mb2["Exp_USD"], "B2_OOS_MaxDD_USD": mb2["MaxDD_USD"],
            # Dev (2014-2025) vs 2026 Holdout
            "Dev14_25_Stops": mdev["Stops"], "Dev14_25_StopRate_Pct": mdev["StopRate_Pct"],
            "Dev14_25_Step4P_Pct": mdev["Step4Plus_Pct"], "Dev14_25_Net_USD": mdev["Net_USD"], "Dev14_25_PF": mdev["PF"],
            "H2026_Kept": mh26["N_Kept"], "H2026_Stops": mh26["Stops"], "H2026_StopRate_Pct": mh26["StopRate_Pct"],
            "H2026_Net_USD": mh26["Net_USD"], "H2026_PF": mh26["PF"],
            # Era & LOYO
            "Era1_Net": era_nets["Era1_2014_2018"], "Era2_Net": era_nets["Era2_2019_2022"],
            "Era3_Net": era_nets["Era3_2023_2025"], "Era4_2026_Net": era_nets["Holdout_2026"],
            "Eras_BeatCtrl_Exp_of_4": eras_beat_exp,
            "Eras_BeatCtrl_SR_of_4": eras_beat_sr,
            "LOYO_PosNet_of_13": loyo_pos_net,
            "LOYO_BeatCtrlExp_of_13": loyo_beat_ctrl_exp,
            # Pure OOS Purged Expanding Walk-Forward (2018-2026)
            "WF_OOS_Kept": mwf["N_Kept"], "WF_OOS_Removed": mwf["N_Removed"], "WF_OOS_Ret_Pct": mwf["Ret_Pct"],
            "WF_OOS_Stops": mwf["Stops"], "WF_OOS_StopRate_Pct": mwf["StopRate_Pct"],
            "WF_OOS_Step4P_Pct": mwf["Step4Plus_Pct"], "WF_OOS_Step5_Pct": mwf["Step5_Pct"],
            "WF_OOS_Net_USD": mwf["Net_USD"], "WF_OOS_PF": mwf["PF"], "WF_OOS_Exp_USD": mwf["Exp_USD"],
            "WF_OOS_MaxDD_USD": mwf["MaxDD_USD"], "WF_OOS_Ret_to_MaxDD": mwf["Ret_to_MaxDD"],
            "WF_YrsBeatExp_of_9": wf_yrs_beat_exp, "WF_YrsBeatSR_of_9": wf_yrs_beat_sr,
            "WF_TotalPurged": total_purged,
            # Centered MBB L=6 (Full)
            "MBB6_dStop_pp": mbb6["dStop_pp"], "MBB6_dStop_CI95_Lo": mbb6["dStop_CI95_Lo"], "MBB6_dStop_CI95_Hi": mbb6["dStop_CI95_Hi"],
            "MBB6_dStop_p2": mbb6["dStop_p2"], "MBB6_dStop_p1": mbb6["dStop_p1"],
            "MBB6_dStep4_pp": mbb6["dStep4_pp"], "MBB6_dStep4_p2": mbb6["dStep4_p2"], "MBB6_dStep4_p1": mbb6["dStep4_p1"],
            "MBB6_dStep5_pp": mbb6["dStep5_pp"], "MBB6_dStep5_p2": mbb6["dStep5_p2"], "MBB6_dStep5_p1": mbb6["dStep5_p1"],
            "MBB6_dExp_USD": mbb6["dExp_USD"], "MBB6_dExp_CI95_Lo": mbb6["dExp_CI95_Lo"], "MBB6_dExp_CI95_Hi": mbb6["dExp_CI95_Hi"],
            "MBB6_dExp_p2": mbb6["dExp_p2"], "MBB6_dExp_p1": mbb6["dExp_p1"],
            "MBB6_dPF": mbb6["dPF"], "MBB6_dPF_p2": mbb6["dPF_p2"], "MBB6_dPF_p1": mbb6["dPF_p1"],
            # Centered MBB L=12 (Full robustness check)
            "MBB12_dStop_p1": mbb12["dStop_p1"], "MBB12_dStep4_p1": mbb12["dStep4_p1"], "MBB12_dExp_p1": mbb12["dExp_p1"],
            # Centered MBB L=6 (PURE OOS WALK-FORWARD 2018-2026!)
            "WF_MBB6_dStop_pp": mbb_wf["dStop_pp"], "WF_MBB6_dStop_p1": mbb_wf["dStop_p1"], "WF_MBB6_dStop_p2": mbb_wf["dStop_p2"],
            "WF_MBB6_dStep4_pp": mbb_wf["dStep4_pp"], "WF_MBB6_dStep4_p1": mbb_wf["dStep4_p1"],
            "WF_MBB6_dStep5_pp": mbb_wf["dStep5_pp"], "WF_MBB6_dStep5_p1": mbb_wf["dStep5_p1"],
            "WF_MBB6_dExp_USD": mbb_wf["dExp_USD"], "WF_MBB6_dExp_p1": mbb_wf["dExp_p1"], "WF_MBB6_dExp_p2": mbb_wf["dExp_p2"],
            "WF_MBB6_dPF": mbb_wf["dPF"], "WF_MBB6_dPF_p1": mbb_wf["dPF_p1"],
            # Exact Fisher Kept vs Removed
            "Fisher_Stop_OR": or_st, "Fisher_Stop_p1": p_f_st,
            "Fisher_Step4P_OR": or_s4, "Fisher_Step4P_p1": p_f_s4,
            "Fisher_Step5_OR": or_s5, "Fisher_Step5_p1": p_f_s5,
            "WF_Fisher_Stop_p1": p_wf_st, "WF_Fisher_Step4P_p1": p_wf_s4, "WF_Fisher_Step5_p1": p_wf_s5,
        })

    cdf = pd.DataFrame(cand_rows)

    # Multiple-testing correction (excluding Control row C00)
    non_ctrl = cdf["FilterID"] != "C00_T01_CONTROL"
    for pcol, qcol, hcol in [
        ("MBB6_dStop_p1", "BH_q_MBB6_Stop", "Holm_MBB6_Stop"),
        ("MBB6_dStep4_p1", "BH_q_MBB6_Step4", "Holm_MBB6_Step4"),
        ("MBB6_dStep5_p1", "BH_q_MBB6_Step5", "Holm_MBB6_Step5"),
        ("MBB6_dExp_p1", "BH_q_MBB6_Exp", "Holm_MBB6_Exp"),
        ("WF_MBB6_dStop_p1", "BH_q_WF_Stop", "Holm_WF_Stop"),
        ("WF_MBB6_dExp_p1", "BH_q_WF_Exp", "Holm_WF_Exp"),
        ("Fisher_Stop_p1", "BH_q_Fisher_Stop", "Holm_Fisher_Stop"),
        ("WF_Fisher_Stop_p1", "BH_q_WF_Fisher_Stop", "Holm_WF_Fisher_Stop"),
    ]:
        q_arr = np.full(len(cdf), np.nan)
        h_arr = np.full(len(cdf), np.nan)
        q_arr[non_ctrl] = bh_fdr(cdf.loc[non_ctrl, pcol].to_numpy())
        h_arr[non_ctrl] = holm_bonferroni(cdf.loc[non_ctrl, pcol].to_numpy())
        cdf[qcol] = np.round(q_arr, 5)
        cdf[hcol] = np.round(h_arr, 5)

    # Assign strict evidence verdict (NEVER confirm without valid OOS + statistical evidence!)
    ctrl_row = cdf[cdf["FilterID"] == "C00_T01_CONTROL"].iloc[0]
    verdicts = []
    for _, r in cdf.iterrows():
        if r["FilterID"] == "C00_T01_CONTROL":
            verdicts.append("CONTROL_BASELINE")
            continue
        # Check OOS conditions (both B2 OOS & Purged WF 2018-2026!)
        oos_stop_better = (r["B2_OOS_StopRate_Pct"] < ctrl_row["B2_OOS_StopRate_Pct"]) and (r["WF_OOS_StopRate_Pct"] < ctrl_row["WF_OOS_StopRate_Pct"])
        oos_exp_better = (r["B2_OOS_Exp_USD"] > ctrl_row["B2_OOS_Exp_USD"]) and (r["WF_OOS_Exp_USD"] > ctrl_row["WF_OOS_Exp_USD"])
        b1_also_better = (r["B1_StopRate_Pct"] < ctrl_row["B1_StopRate_Pct"]) and (r["B1_Exp_USD"] > ctrl_row["B1_Exp_USD"])
        mdd_better = r["Full_MaxDD_USD"] < ctrl_row["Full_MaxDD_USD"]
        dev_pos = r["Dev14_25_Net_USD"] > ctrl_row["Dev14_25_Net_USD"]
        dir_ok = r["Dir_Imbal_pp"] <= 8.0

        # Statistical criteria
        fdr_stop_full = (r["BH_q_MBB6_Stop"] <= 0.10) or (r["BH_q_Fisher_Stop"] <= 0.10)
        fdr_stop_wf = (r["BH_q_WF_Stop"] <= 0.10) or (r["BH_q_WF_Fisher_Stop"] <= 0.10)
        fdr_exp_wf = r["BH_q_WF_Exp"] <= 0.10
        nom_wf = (r["WF_MBB6_dStop_p1"] < 0.05) or (r["WF_MBB6_dExp_p1"] < 0.05) or (r["WF_Fisher_Stop_p1"] < 0.05)
        nom_full = (r["MBB6_dStop_p1"] < 0.05) or (r["MBB6_dExp_p1"] < 0.05)

        if r["Full_Exp_USD"] < ctrl_row["Full_Exp_USD"] and r["WF_OOS_Exp_USD"] < ctrl_row["WF_OOS_Exp_USD"]:
            verdicts.append("HARMFUL_OR_INFERIOR_REJECTED")
        elif oos_stop_better and oos_exp_better and b1_also_better and dev_pos and dir_ok and fdr_stop_full and (fdr_stop_wf or fdr_exp_wf):
            verdicts.append("STRONG_CANDIDATE_FDR_OOS_PASS")
        elif oos_stop_better and oos_exp_better and b1_also_better and dev_pos and dir_ok and nom_wf and nom_full:
            verdicts.append("CONFIRMED_OOS_NOMINAL_PROMISING")
        elif oos_stop_better and oos_exp_better and (nom_full or nom_wf):
            verdicts.append("MODERATE_OOS_NEEDS_MT5_CONFIRM")
        elif (r["B1_Exp_USD"] > ctrl_row["B1_Exp_USD"]) and not oos_exp_better:
            verdicts.append("IS_ONLY_OVERFIT_REJECTED")
        else:
            verdicts.append("INSUFFICIENT_EVIDENCE_REJECTED")
    cdf["StatisticalVerdict"] = verdicts

    cdf.to_csv(RES_DIR / "03b_all_candidates_full_validation.csv", index=False)
    pd.DataFrame(wf_fold_rows).to_csv(RES_DIR / "03c_purged_wf_year_by_year.csv", index=False)

    # Perturbation sensitivity audit
    pert_df = run_perturbation_audit(comp)

    print("\n=== [03] CONTROL BASELINE (FULL / B1 / B2 / WF 2018-2026) ===")
    print(f"  Full (2014-2026): N={ctrl_row['Full_Kept']} | Stops={ctrl_row['Full_Stops']} ({ctrl_row['Full_StopRate_Pct']:.3f}%) | Step4+={ctrl_row['Full_Step4Plus_Pct']:.2f}% | Step5={ctrl_row['Full_Step5_Pct']:.2f}% | Net=${ctrl_row['Full_Net_USD']:.2f} | PF={ctrl_row['Full_PF']:.4f} | Exp=${ctrl_row['Full_Exp_USD']:.3f} | MaxDD=${ctrl_row['Full_MaxDD_USD']:.2f}")
    print(f"  B1 (2014-2020.06): N={ctrl_row['B1_Kept']} | Stops={ctrl_row['B1_Stops']} ({ctrl_row['B1_StopRate_Pct']:.3f}%) | Net=${ctrl_row['B1_Net_USD']:.2f} | PF={ctrl_row['B1_PF']:.4f} | Exp=${ctrl_row['B1_Exp_USD']:.3f}")
    print(f"  B2 (2020.06-2026): N={ctrl_row['B2_OOS_Kept']} | Stops={ctrl_row['B2_OOS_Stops']} ({ctrl_row['B2_OOS_StopRate_Pct']:.3f}%) | Net=${ctrl_row['B2_OOS_Net_USD']:.2f} | PF={ctrl_row['B2_OOS_PF']:.4f} | Exp=${ctrl_row['B2_OOS_Exp_USD']:.3f}")
    print(f"  WF OOS (2018-26):  N={ctrl_row['WF_OOS_Kept']} | Stops={ctrl_row['WF_OOS_Stops']} ({ctrl_row['WF_OOS_StopRate_Pct']:.3f}%) | Step4+={ctrl_row['WF_OOS_Step4P_Pct']:.2f}% | Step5={ctrl_row['WF_OOS_Step5_Pct']:.2f}% | Net=${ctrl_row['WF_OOS_Net_USD']:.2f} | PF={ctrl_row['WF_OOS_PF']:.4f} | Exp=${ctrl_row['WF_OOS_Exp_USD']:.3f} | MaxDD=${ctrl_row['WF_OOS_MaxDD_USD']:.2f}")

    print("\n=== VERDICT COUNTS ===")
    print(cdf["StatisticalVerdict"].value_counts().to_string())

    show_cols = [
        "FilterID", "TargetTier", "Full_Kept", "Full_Ret_Pct", "Full_Stops", "Full_StopRate_Pct",
        "Full_Step4Plus_Pct", "Full_Step5_Pct", "Full_Net_USD", "Full_PF", "Full_MaxDD_USD",
        "WF_OOS_Ret_Pct", "WF_OOS_StopRate_Pct", "WF_OOS_Step4P_Pct", "WF_OOS_Net_USD", "WF_OOS_PF",
        "MBB6_dStop_p1", "BH_q_MBB6_Stop", "WF_MBB6_dStop_p1", "WF_MBB6_dExp_p1", "StatisticalVerdict"
    ]
    for tier in ["Ref_HighRet", "Tier_70", "Tier_50", "Tier_30"]:
        print(f"\n=== CANDIDATES IN {tier} (sorted by WF_OOS_PF desc) ===")
        sub = cdf[cdf["TargetTier"] == tier].sort_values(["WF_OOS_PF", "Full_PF"], ascending=False)
        print(sub[show_cols].to_string(index=False))

    print("\n=== TOP 12 UNIVARIATE FEATURES IN 03a BY WF_OOS_PF (per Tier) ===")
    for tier in ["Tier_70", "Tier_50", "Tier_30"]:
        sub = uni_df[uni_df["Target_Tier"] == tier].sort_values("WF_OOS_PF", ascending=False).head(10)
        print(f"\n--- Univariate {tier} ---")
        print(sub[[
            "Feature", "Family", "Full_Ret_Pct", "Full_Stops", "Full_StopRate_Pct", "Full_Step4Plus_Pct", "Full_Step5_Pct",
            "Full_Net_USD", "Full_PF", "Full_MaxDD_USD", "B2_OOS_StopRate_Pct", "B2_OOS_PF",
            "WF_OOS_StopRate_Pct", "WF_OOS_PF", "WF_OOS_Net_USD", "WF_YrsBeatExp_of_9", "Fisher_Stop_p1"
        ]].to_string(index=False))


if __name__ == "__main__":
    main()
