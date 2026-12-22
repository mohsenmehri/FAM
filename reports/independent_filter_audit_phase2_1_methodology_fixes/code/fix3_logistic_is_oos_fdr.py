#!/usr/bin/env python3
"""Fix 5: Strict In-Sample / Out-of-Sample Separation in Logistic Regression & Multiple-Testing Correction.

Fixes Phase 2 mod3_divergence_quality.py which fitted multivariate logistic models and BH-FDR on
the pooled 12-year dataset (mixing In-Sample 2014-2018 with Out-of-Sample 2019-2025).

Provides for all 31 features x 3 targets (IsStep4, IsStep5, IsStop):
  1. Phase 2 Pooled Full-Sample (2014-2025) baseline for exact Before-vs-After comparison
  2. Strict In-Sample (2014-2018) fit + IS-only BH-FDR (m=31)
  3. Strict Out-of-Sample independent refits (2019-2024, 2025, and 2019-2025) with:
     - Sign consistency check (sign(beta_OOS) == sign(beta_IS))
     - Unconditional OOS BH-FDR (m=31)
     - Two-stage conditional replication OOS BH-FDR strictly over IS-screened survivors (p_IS < 0.05)
  4. Zero-Refit Frozen-IS Predictive OOS Lift (Full [feat + log(D) + IsBuy] vs Control [log(D) + IsBuy]):
     - Delta LogLoss, Delta Brier, Delta AUC on untouched 2019-2025 (and 2019-2024, 2025)
     - Stationary-Bootstrap (L=6 months) p-value + BH-FDR on OOS LogLoss gain!

Generates:
  - 05_logistic_is_oos_split_and_fdr.csv
"""
from __future__ import annotations

import pathlib
from typing import Dict, List, Tuple

import numpy as np
import pandas as pd
from scipy import stats
from scipy.optimize import minimize
from sklearn.metrics import roc_auc_score

from fix_common import SEED, bh_fdr
from fix2_block_bootstrap_and_wrc import generate_stationary_bootstrap_indices


def build_feature_specs(df: pd.DataFrame) -> List[Tuple[str, str, pd.Series]]:
    """Exact same 31 real-time causal features audited in Phase 2 mod3_divergence_quality.py."""
    return [
        ("1_RSI_Strength", "RSISpread_abs (|P3_RSI - P1_RSI|)", df["RSISpread_abs"]),
        ("1_RSI_Strength", "RSI_Leg23_abs (|P3_RSI - P2_RSI|)", (pd.to_numeric(df["P3RSI"], errors="coerce") - pd.to_numeric(df["P2RSI"], errors="coerce")).abs()),
        ("2_Pivot_Prominence", "MinPromATR14", pd.to_numeric(df["MinPromATR14"], errors="coerce")),
        ("2_Pivot_Prominence", "PromP3ATR14", pd.to_numeric(df["PromP3ATR14"], errors="coerce")),
        ("3_Price_Displacement", "PriceSpreadATR14", pd.to_numeric(df["PriceSpreadATR14"], errors="coerce")),
        ("3_Price_Displacement", "PriceSpreadATR4", pd.to_numeric(df["PriceSpreadATR4"], errors="coerce")),
        ("4_Pivot_Symmetry", "GapSymmetry (min/max Gap)", pd.to_numeric(df["GapSymmetry"], errors="coerce")),
        ("4_Pivot_Symmetry", "DivSpan (P3-P1 bars)", pd.to_numeric(df["Span"], errors="coerce")),
        ("4_Pivot_Symmetry", "Gap12 (P2-P1 bars)", pd.to_numeric(df["Gap12"], errors="coerce")),
        ("4_Pivot_Symmetry", "Gap23 (P3-P2 bars)", pd.to_numeric(df["Gap23"], errors="coerce")),
        ("5_MTF_Trend", "M5_DI_Signed (shift=1)", df["M5_DI_Signed"]),
        ("5_MTF_Trend", "M15_DI_Signed (shift=1)", df["M15_DI_Signed"]),
        ("5_MTF_Trend", "M30_DI_Signed (shift=1)", df["M30_DI_Signed"]),
        ("5_MTF_Trend", "H1_DI_Signed (shift=1)", df["H1_DI_Signed"]),
        ("5_MTF_Trend", "H4_DI_Signed (shift=1)", df["H4_DI_Signed"]),
        ("5_MTF_Trend", "M15_ADX (shift=1)", pd.to_numeric(df["M15_ADX"], errors="coerce")),
        ("5_MTF_Trend", "H1_ADX (shift=1)", pd.to_numeric(df["H1_ADX"], errors="coerce")),
        ("6_EMA200_Distance", "M1_EMA200Dist_Signed (ATR)", df["M1_EMA200Dist_Signed"]),
        ("6_EMA200_Distance", "M5_EMA200Dist_Signed (ATR)", df["M5_EMA200Dist_Signed"]),
        ("6_EMA200_Distance", "M15_EMA200Dist_Signed (ATR)", df["M15_EMA200Dist_Signed"]),
        ("6_EMA200_Distance", "H1_EMA200Dist_Signed (ATR)", df["H1_EMA200Dist_Signed"]),
        ("6_EMA200_Distance", "TargetEMA200_Dist_in_D", df["TargetEMA200_Dist_in_D"]),
        ("7_Gann_Alignment", "Gann_Aligned_Count (0..6 TFs)", pd.to_numeric(df["Gann_Aligned_Count"], errors="coerce")),
        ("7_Gann_Alignment", "Gann_M1_Aligned (0/1)", pd.to_numeric(df["Gann_M1_Aligned"], errors="coerce")),
        ("7_Gann_Alignment", "Gann_M1_Dist1x1ATR_Signed", np.where(df["IsBuy"], 1.0, -1.0) * pd.to_numeric(df["Gann_M1_Dist1x1ATR"], errors="coerce")),
        ("8_RSI_Pivot_Lag", "RSILag3 (P3 bar - P3 RSI bar)", df["RSILag3_int"].astype(float)),
        ("8_RSI_Pivot_Lag", "RSILag1 (P1 bar - P1 RSI bar)", pd.to_numeric(df["RSILag1"], errors="coerce")),
        ("8_RSI_Pivot_Lag", "RSILag2 (P2 bar - P2 RSI bar)", pd.to_numeric(df["RSILag2"], errors="coerce")),
        ("0_Ref_LadderScale", "D_bps (D / GoldPrice * 1e4)", df["D_bps"]),
        ("0_Ref_LadderScale", "D_USD (BaseATRDistance)", df["D"]),
        ("0_Ref_LadderScale", "SpreadToD (Spread / D)", df["SpreadToD"]),
    ]


def _fit_logit(X: np.ndarray, y: np.ndarray, l2: float = 1e-6) -> Tuple[np.ndarray, np.ndarray]:
    def nll(w: np.ndarray) -> float:
        z = np.clip(X @ w, -30.0, 30.0)
        return float(np.sum(np.logaddexp(0.0, z) - y * z) + l2 * np.sum(w[1:] ** 2))

    def grad(w: np.ndarray) -> np.ndarray:
        z = np.clip(X @ w, -30.0, 30.0)
        p = 1.0 / (1.0 + np.exp(-z))
        g = X.T @ (p - y)
        g[1:] += 2.0 * l2 * w[1:]
        return g

    res = minimize(nll, np.zeros(X.shape[1]), jac=grad, method="BFGS")
    w = res.x
    z_lin = np.clip(X @ w, -30.0, 30.0)
    p_hat = 1.0 / (1.0 + np.exp(-z_lin))
    W = p_hat * (1.0 - p_hat)
    H = (X.T * W) @ X + np.diag([0.0] + [2.0 * l2] * (X.shape[1] - 1))
    try:
        cov = np.linalg.inv(H)
        ses = np.sqrt(np.maximum(np.diag(cov), 1e-18))
    except np.linalg.LinAlgError:
        ses = np.full(X.shape[1], np.nan)
    return w, ses


def fit_partial_logit_on_mask(
    df: pd.DataFrame,
    feat: pd.Series,
    target_col: str,
    mask: pd.Series,
    mu_ref: float | None = None,
    sd_ref: float | None = None,
    include_year: bool = True,
) -> Dict[str, float]:
    sub = pd.DataFrame({
        "x": pd.to_numeric(feat, errors="coerce"),
        "logD": np.log(df["D"].clip(lower=1e-4)),
        "buy": df["IsBuy"].astype(float),
        "yr": (df["Year"] - 2020.0) / 5.0,
        "y": df[target_col].astype(float),
    }).loc[mask].dropna()

    n = len(sub)
    n_pos = int(sub["y"].sum()) if n > 0 else 0
    if n < 50 or n_pos < 5 or (n - n_pos) < 5 or sub["x"].std() < 1e-12:
        return {"N": n, "Events": n_pos, "Beta": np.nan, "OR": np.nan, "z": np.nan, "p": np.nan, "mu": np.nan, "sd": np.nan}

    mu = float(sub["x"].mean()) if mu_ref is None else float(mu_ref)
    sd = float(sub["x"].std()) if sd_ref is None else float(sd_ref)
    if not np.isfinite(sd) or sd < 1e-12:
        return {"N": n, "Events": n_pos, "Beta": np.nan, "OR": np.nan, "z": np.nan, "p": np.nan, "mu": mu, "sd": sd}

    xz = (sub["x"].to_numpy() - mu) / sd
    cols = [np.ones(n), xz, sub["logD"].to_numpy(), sub["buy"].to_numpy()]
    if include_year and sub["yr"].nunique() > 1:
        cols.append(sub["yr"].to_numpy())
    X = np.column_stack(cols)
    y = sub["y"].to_numpy()
    w, ses = _fit_logit(X, y)
    beta = float(w[1])
    se = float(ses[1])
    z_val = beta / se if np.isfinite(se) and se > 0 else np.nan
    p_val = float(2.0 * stats.norm.sf(abs(z_val))) if np.isfinite(z_val) else np.nan
    return {
        "N": n,
        "Events": n_pos,
        "Beta": round(beta, 4),
        "OR": round(float(np.exp(np.clip(beta, -20, 20))), 4),
        "z": round(z_val, 3) if np.isfinite(z_val) else np.nan,
        "p": round(p_val, 6) if np.isfinite(p_val) else np.nan,
        "mu": mu,
        "sd": sd,
    }


def eval_frozen_is_predictive_oos(
    df: pd.DataFrame,
    feat: pd.Series,
    target_col: str,
    is_mask: pd.Series,
    oos_mask: pd.Series,
    oos_months: List[str],
    bidx_sb6: np.ndarray,
) -> Dict[str, float]:
    """Fit Full [z_IS(x) + log(D) + IsBuy] and Control [log(D) + IsBuy] STRICTLY on IS (2014-2018),
    freeze all parameters, and evaluate predictive probability lift on untouched OOS!
    """
    base_df = pd.DataFrame({
        "x": pd.to_numeric(feat, errors="coerce"),
        "logD": np.log(df["D"].clip(lower=1e-4)),
        "buy": df["IsBuy"].astype(float),
        "y": df[target_col].astype(float),
        "ym": df["CloseYearMonth"],
    })
    tr = base_df.loc[is_mask].dropna()
    te = base_df.loc[oos_mask].dropna()
    if len(tr) < 100 or len(te) < 50 or tr["y"].sum() < 5 or te["y"].sum() < 5 or tr["x"].std() < 1e-12:
        return {
            "FrozenIS_OOS_DeltaLogLoss": np.nan,
            "FrozenIS_OOS_DeltaBrier": np.nan,
            "FrozenIS_OOS_BaseAUC": np.nan,
            "FrozenIS_OOS_FullAUC": np.nan,
            "FrozenIS_OOS_DeltaAUC": np.nan,
            "FrozenIS_OOS_LLGain_SB6_p": np.nan,
        }

    mu_x = float(tr["x"].mean())
    sd_x = float(tr["x"].std())
    mu_d = float(tr["logD"].mean())
    sd_d = float(tr["logD"].std())

    X_tr_base = np.column_stack([np.ones(len(tr)), (tr["logD"].to_numpy() - mu_d) / sd_d, tr["buy"].to_numpy()])
    X_tr_full = np.column_stack([np.ones(len(tr)), (tr["x"].to_numpy() - mu_x) / sd_x, (tr["logD"].to_numpy() - mu_d) / sd_d, tr["buy"].to_numpy()])
    y_tr = tr["y"].to_numpy()

    w_base, _ = _fit_logit(X_tr_base, y_tr, l2=1e-4)
    w_full, _ = _fit_logit(X_tr_full, y_tr, l2=1e-4)

    X_te_base = np.column_stack([np.ones(len(te)), (te["logD"].to_numpy() - mu_d) / sd_d, te["buy"].to_numpy()])
    X_te_full = np.column_stack([np.ones(len(te)), (te["x"].to_numpy() - mu_x) / sd_x, (te["logD"].to_numpy() - mu_d) / sd_d, te["buy"].to_numpy()])
    y_te = te["y"].to_numpy()

    p_base = np.clip(1.0 / (1.0 + np.exp(-np.clip(X_te_base @ w_base, -30, 30))), 1e-9, 1.0 - 1e-9)
    p_full = np.clip(1.0 / (1.0 + np.exp(-np.clip(X_te_full @ w_full, -30, 30))), 1e-9, 1.0 - 1e-9)

    ll_base_i = -(y_te * np.log(p_base) + (1.0 - y_te) * np.log(1.0 - p_base))
    ll_full_i = -(y_te * np.log(p_full) + (1.0 - y_te) * np.log(1.0 - p_full))
    # Positive gain means Full model has LOWER out-of-sample log-loss than Control model
    gain_i = ll_base_i - ll_full_i

    delta_ll = float(gain_i.mean())
    delta_brier = float(np.mean((y_te - p_base) ** 2) - np.mean((y_te - p_full) ** 2))
    auc_base = float(roc_auc_score(y_te, p_base))
    auc_full = float(roc_auc_score(y_te, p_full))

    # Aggregate per-trade OOS log-loss gains by OOS CloseYearMonth and run Stationary Bootstrap (L=6m)
    m_to_idx = {m: i for i, m in enumerate(oos_months)}
    v_mo = np.zeros(len(oos_months), dtype=np.float64)
    for ym_val, g_val in zip(te["ym"].to_numpy(), gain_i):
        idx_m = m_to_idx.get(ym_val)
        if idx_m is not None:
            v_mo[idx_m] += float(g_val)
    b_sums = v_mo[bidx_sb6].sum(axis=1)
    p_sb = float((np.sum(b_sums <= 0.0) + 1) / (len(b_sums) + 1))

    return {
        "FrozenIS_OOS_DeltaLogLoss": round(delta_ll, 6),
        "FrozenIS_OOS_DeltaBrier": round(delta_brier, 6),
        "FrozenIS_OOS_BaseAUC": round(auc_base, 4),
        "FrozenIS_OOS_FullAUC": round(auc_full, 4),
        "FrozenIS_OOS_DeltaAUC": round(auc_full - auc_base, 4),
        "FrozenIS_OOS_LLGain_SB6_p": round(p_sb, 6),
    }


def run_logistic_is_oos_audit(df: pd.DataFrame, out_dir: pathlib.Path) -> pd.DataFrame:
    specs = build_feature_specs(df)

    m_full = pd.Series(True, index=df.index)
    m_is = df["Year"] <= 2018                             # In-Sample: 2014-2018 (N=1,932)
    m_oos_19_24 = (df["Year"] >= 2019) & (df["Year"] <= 2024)  # OOS Main: 2019-2024 (N=3,272)
    m_oos_2025 = df["Year"] == 2025                       # OOS Stress: 2025 (N=538)
    m_oos_all = df["Year"] >= 2019                        # OOS Pooled: 2019-2025 (N=3,810)

    oos_months = sorted(df.loc[m_oos_all, "CloseYearMonth"].unique())
    rng = np.random.default_rng(SEED + 555)
    bidx_sb6 = generate_stationary_bootstrap_indices(len(oos_months), mean_block_len=6.0, B=2000, rng=rng)

    all_rows = []
    for target_col in ["IsStep4", "IsStep5", "IsStop"]:
        t_rows = []
        for fam, fname, raw_ser in specs:
            ser = pd.Series(raw_ser, index=df.index, dtype=float)

            # 1. Phase 2 Pooled Full-Sample (for exact Before-vs-After comparison)
            r_full = fit_partial_logit_on_mask(df, ser, target_col, m_full, include_year=True)
            # 2. Strict In-Sample (2014-2018)
            r_is = fit_partial_logit_on_mask(df, ser, target_col, m_is, include_year=True)
            # 3. Strict OOS Independent Refits (using IS mean/std so betas are on identical 1-SD_IS scale!)
            r_oos_19_24 = fit_partial_logit_on_mask(df, ser, target_col, m_oos_19_24, mu_ref=r_is["mu"], sd_ref=r_is["sd"], include_year=True)
            r_oos_2025 = fit_partial_logit_on_mask(df, ser, target_col, m_oos_2025, mu_ref=r_is["mu"], sd_ref=r_is["sd"], include_year=False)
            r_oos_all = fit_partial_logit_on_mask(df, ser, target_col, m_oos_all, mu_ref=r_is["mu"], sd_ref=r_is["sd"], include_year=True)

            # Sign consistency IS vs OOS
            sign_match_19_25 = int(
                np.isfinite(r_is["Beta"]) and np.isfinite(r_oos_all["Beta"]) and (r_is["Beta"] * r_oos_all["Beta"] > 0)
            )
            sign_match_19_24 = int(
                np.isfinite(r_is["Beta"]) and np.isfinite(r_oos_19_24["Beta"]) and (r_is["Beta"] * r_oos_19_24["Beta"] > 0)
            )
            sign_match_2025 = int(
                np.isfinite(r_is["Beta"]) and np.isfinite(r_oos_2025["Beta"]) and (r_is["Beta"] * r_oos_2025["Beta"] > 0)
            )

            # 4. Zero-Refit Frozen-IS Predictive OOS Evaluation (2019-2025)
            pred_oos = eval_frozen_is_predictive_oos(df, ser, target_col, m_is, m_oos_all, oos_months, bidx_sb6)

            t_rows.append({
                "Target": target_col,
                "Family": fam,
                "Feature": fname,
                # Phase 2 Pooled reference
                "Phase2_Pooled_Beta": r_full["Beta"],
                "Phase2_Pooled_OR": r_full["OR"],
                "Phase2_Pooled_z": r_full["z"],
                "Phase2_Pooled_p": r_full["p"],
                # Strict IS (2014-2018)
                "IS14_18_N": r_is["N"],
                "IS14_18_Events": r_is["Events"],
                "IS14_18_Beta": r_is["Beta"],
                "IS14_18_OR": r_is["OR"],
                "IS14_18_z": r_is["z"],
                "IS14_18_p": r_is["p"],
                # Strict OOS Main (2019-2024)
                "OOS19_24_Beta": r_oos_19_24["Beta"],
                "OOS19_24_z": r_oos_19_24["z"],
                "OOS19_24_p": r_oos_19_24["p"],
                # Strict OOS Stress (2025)
                "OOS2025_Beta": r_oos_2025["Beta"],
                "OOS2025_z": r_oos_2025["z"],
                "OOS2025_p": r_oos_2025["p"],
                # Strict OOS Pooled (2019-2025)
                "OOS19_25_N": r_oos_all["N"],
                "OOS19_25_Events": r_oos_all["Events"],
                "OOS19_25_Beta": r_oos_all["Beta"],
                "OOS19_25_OR": r_oos_all["OR"],
                "OOS19_25_z": r_oos_all["z"],
                "OOS19_25_p": r_oos_all["p"],
                "SignMatch_IS_OOS19_24": sign_match_19_24,
                "SignMatch_IS_OOS2025": sign_match_2025,
                "SignMatch_IS_OOS19_25": sign_match_19_25,
                **pred_oos,
            })

        tdf = pd.DataFrame(t_rows)
        # Apply SEPARATE BH-FDR within each target (m=31) for Pooled, IS, OOS19_24, OOS2025, OOS19_25, and Frozen-IS LLGain
        tdf["Phase2_Pooled_qBH"] = np.round(bh_fdr(tdf["Phase2_Pooled_p"].to_numpy()), 6)
        tdf["IS14_18_qBH"] = np.round(bh_fdr(tdf["IS14_18_p"].to_numpy()), 6)
        tdf["OOS19_24_qBH_all31"] = np.round(bh_fdr(tdf["OOS19_24_p"].to_numpy()), 6)
        tdf["OOS2025_qBH_all31"] = np.round(bh_fdr(tdf["OOS2025_p"].to_numpy()), 6)
        tdf["OOS19_25_qBH_all31"] = np.round(bh_fdr(tdf["OOS19_25_p"].to_numpy()), 6)
        tdf["FrozenIS_OOS_LLGain_qBH"] = np.round(bh_fdr(tdf["FrozenIS_OOS_LLGain_SB6_p"].to_numpy()), 6)

        # Two-Stage Conditional Replication BH-FDR: ONLY test features that passed IS screening (IS p < 0.05)
        is_screened = (tdf["IS14_18_p"] < 0.05).fillna(False)
        n_screened = int(is_screened.sum())
        cond_q = np.full(len(tdf), np.nan)
        if n_screened > 0:
            # One-sided replication p-value in the IS-predicted direction!
            p_rep_1s = np.where(
                tdf.loc[is_screened, "SignMatch_IS_OOS19_25"] == 1,
                tdf.loc[is_screened, "OOS19_25_p"] / 2.0,
                1.0 - tdf.loc[is_screened, "OOS19_25_p"] / 2.0,
            )
            cond_q[is_screened.to_numpy()] = bh_fdr(p_rep_1s)
        tdf["IS_Screened_p05"] = is_screened.astype(int)
        tdf["TwoStage_OOS19_25_qBH_CondOnIS"] = np.round(cond_q, 6)

        # Strict Replication Verdict (NEVER approve based solely on Pooled p or OOS alone!)
        def classify(r) -> str:
            if pd.isna(r["IS14_18_p"]) or pd.isna(r["OOS19_25_p"]):
                return "INSUFFICIENT_EVENTS"
            in_is = bool(r["IS14_18_p"] < 0.05)
            rep_oos = (r["SignMatch_IS_OOS19_25"] == 1) and (r["OOS19_25_qBH_all31"] < 0.05)
            rep_frozen = (pd.notna(r["FrozenIS_OOS_DeltaLogLoss"]) and r["FrozenIS_OOS_DeltaLogLoss"] > 0 and r["FrozenIS_OOS_LLGain_qBH"] < 0.05)
            if in_is and rep_oos and rep_frozen:
                return "CONFIRMED_BOTH_IS_OOS_AND_FROZEN_PRED"
            if in_is and rep_oos:
                return "REPLICATED_IN_BOTH_IS_AND_OOS"
            if (not in_is) and rep_oos and rep_frozen:
                return "OOS_PREDICTIVE_ONLY_NOT_IN_IS"
            if (not in_is) and rep_oos:
                return "OOS_ONLY_NOT_IN_IS"
            if in_is and (not rep_oos):
                return "IS_ONLY_FAILED_OOS_REPLICATION"
            if r["Phase2_Pooled_qBH"] < 0.05:
                return "POOLED_ARTIFACT_WEAK_IN_SPLIT"
            return "NO_EFFECT"

        tdf["SplitReplicationVerdict"] = tdf.apply(classify, axis=1)
        all_rows.append(tdf)

    res = pd.concat(all_rows, ignore_index=True)
    res.to_csv(out_dir / "05_logistic_is_oos_split_and_fdr.csv", index=False)
    return res
