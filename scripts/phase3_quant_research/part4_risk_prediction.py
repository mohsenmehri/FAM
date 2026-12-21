#!/usr/bin/env python3
"""
Phase 3 — Part 4: Independent Risk Prediction & Strict Causal Expanding Walk-Forward Modeling

3 Independent Targets:
  - Target A: MaxStep >= 4 (664 / 5,742 = 11.56%)
  - Target B: MaxStep >= 5 (261 / 5,742 = 4.55%)
  - Target C: ACCOUNT_STOP + Broker Stop-Out #5742 (96 / 5,742 = 1.67%)

7 Models + 2 Baselines:
  - SimpleRule (interpretable directional z-score baseline, train-only moments)
  - LogisticRegression (L2 regularized, balanced)
  - DecisionTree (shallow max_depth=3, min_samples_leaf=80)
  - RandomForest (depth=5, min_samples_leaf=40)
  - HistGradientBoosting (depth=3, l2=5.0)
  - XGBoost (depth=3, reg_lambda=5.0)
  - CatBoost (depth=4, l2_leaf_reg=8.0)
  - Baselines: Unfiltered (0%) + Matched-Rate Random Filter (500 Monte Carlo draws per cell!)

Strict Causal Walk-Forward Protocol:
  - Initial Train: 2014–2018 (strictly setups with CloseTime < 2019-01-01 00:00:00)
  - Annual Expanding OOS Validation: 2019, 2020, 2021, 2022, 2023, 2024
  - Separate Regime-Break Stress Period: 2025 (strictly setups with CloseTime < 2025-01-01 in train)
  - Thresholds (5%, 10%, 15%, 20%, 25%, 30%) calibrated STRICTLY on Training 5-fold OOF score quantiles!
  - ALL financial deletion impacts are explicitly marked ARITHMETIC_DELETION_NOT_MT5_BACKTEST.
"""
from __future__ import annotations

import argparse
import json
import math
import sys
import warnings
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Tuple

import numpy as np
from catboost import CatBoostClassifier
from sklearn.ensemble import HistGradientBoostingClassifier, RandomForestClassifier
from sklearn.impute import SimpleImputer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import average_precision_score, roc_auc_score
from sklearn.model_selection import StratifiedKFold
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler
from sklearn.tree import DecisionTreeClassifier
from xgboost import XGBClassifier

warnings.filterwarnings("ignore")

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts.phase3_quant_research.common import (
    FILE2_ROOT_DEFAULT,
    LEAKAGE_AUDIT_REGISTRY,
    OUT_DIR_DEFAULT,
    load_canonical_5742_setups,
    verify_mq5_untouched,
    write_csv,
)

TARGETS = {
    "A_Step4Plus": "y_step4",
    "B_Step5": "y_step5",
    "C_Stop": "y_stop",
}
THRESHOLDS = [5, 10, 15, 20, 25, 30]
TEST_YEARS = [2019, 2020, 2021, 2022, 2023, 2024, 2025]
MODEL_NAMES = [
    "SimpleRule",
    "LogisticRegression",
    "DecisionTree",
    "RandomForest",
    "HistGradientBoosting",
    "XGBoost",
    "CatBoost",
]

# Explicitly excluded from the primary scale-invariant causal feature matrix:
#   - atr_distance_usd: raw USD price-level proxy (non-stationary as XAUUSD tripled $1,200->$4,500)
EXCLUDED_FEATURES = {"atr_distance_usd"}


def _fmt(v, nd=4):
    if v is None or (isinstance(v, float) and (math.isnan(v) or math.isinf(v))):
        return ""
    return f"{float(v):.{nd}f}"


def _calc_pnl_stats(pnls: np.ndarray) -> Tuple[float, float, float]:
    """Return (NetPnL, ProfitFactor, MaxDrawdown_USD) on ordered setup PnLs."""
    if len(pnls) == 0:
        return 0.0, 0.0, 0.0
    net = float(np.sum(pnls))
    gp = float(np.sum(pnls[pnls > 0]))
    gl = float(-np.sum(pnls[pnls < 0]))
    pf = (gp / gl) if gl > 0 else (99.99 if gp > 0 else 0.0)
    eq = np.cumsum(pnls)
    peak = np.maximum.accumulate(np.concatenate(([0.0], eq)))[1:]
    dd = float(np.max(peak - eq)) if len(eq) else 0.0
    return net, pf, dd


def _safe_auc(y_true: np.ndarray, y_score: np.ndarray) -> Tuple[float, float]:
    if len(np.unique(y_true)) < 2:
        return float("nan"), float("nan")
    return float(roc_auc_score(y_true, y_score)), float(average_precision_score(y_true, y_score))


def _bootstrap_auc_ci(y_true: np.ndarray, y_score: np.ndarray, n_boot: int = 300, seed: int = 42) -> Tuple[float, float, float, float]:
    if len(np.unique(y_true)) < 2:
        return float("nan"), float("nan"), float("nan"), float("nan")
    rng = np.random.default_rng(seed)
    n = len(y_true)
    rocs, prs = [], []
    for _ in range(n_boot):
        idx = rng.integers(0, n, size=n)
        yt = y_true[idx]
        if len(np.unique(yt)) < 2:
            continue
        ys = y_score[idx]
        rocs.append(roc_auc_score(yt, ys))
        prs.append(average_precision_score(yt, ys))
    if not rocs:
        return float("nan"), float("nan"), float("nan"), float("nan")
    return (
        float(np.percentile(rocs, 2.5)),
        float(np.percentile(rocs, 97.5)),
        float(np.percentile(prs, 2.5)),
        float(np.percentile(prs, 97.5)),
    )


class SimpleCausalRuleModel:
    """
    Transparent 5-factor pre-Order-1 structural hazard score (train-only z-standardization):
      + emas_against_ratio_24 (higher counter-EMA stack -> higher risk)
      - gann_aligned_count    (fewer aligned Gann fans -> higher risk)
      + M1_atr_regime         (vol-spike news chase -> higher risk)
      - H1_di_aligned         (adverse H1 directional index -> higher risk)
      - H4_roc10_aligned      (adverse H4 momentum -> higher risk)
    """

    def __init__(self, feat_names: List[str]):
        self.feat_names = feat_names
        self.spec = [
            ("emas_against_ratio_24", +1.0),
            ("gann_aligned_count", -1.0),
            ("M1_atr_regime", +1.0),
            ("H1_di_aligned", -1.0),
            ("H4_roc10_aligned", -1.0),
        ]
        self.indices = [(feat_names.index(k), w) for k, w in self.spec]
        self.means_: Dict[int, float] = {}
        self.stds_: Dict[int, float] = {}

    def fit(self, X: np.ndarray, y: np.ndarray) -> "SimpleCausalRuleModel":
        for idx, _ in self.indices:
            col = X[:, idx]
            valid = col[~np.isnan(col)]
            self.means_[idx] = float(np.mean(valid)) if len(valid) else 0.0
            sd = float(np.std(valid)) if len(valid) else 1.0
            self.stds_[idx] = sd if sd > 1e-9 else 1.0
        return self

    def predict_proba(self, X: np.ndarray) -> np.ndarray:
        z_sum = np.zeros(X.shape[0], dtype=np.float64)
        for idx, w in self.indices:
            col = X[:, idx].copy()
            col[np.isnan(col)] = self.means_[idx]
            z = (col - self.means_[idx]) / self.stds_[idx]
            z_sum += w * np.clip(z, -4.0, 4.0)
        # Sigmoid map strictly monotonic in z_sum
        p = 1.0 / (1.0 + np.exp(-z_sum / 3.0))
        return np.column_stack([1.0 - p, p])


def _make_model(name: str, feat_names: List[str], pos_weight: float):
    if name == "SimpleRule":
        return SimpleCausalRuleModel(feat_names)
    if name == "LogisticRegression":
        return Pipeline([
            ("imp", SimpleImputer(strategy="median")),
            ("sc", StandardScaler()),
            ("clf", LogisticRegression(C=0.1, max_iter=1000, class_weight="balanced", random_state=42)),
        ])
    if name == "DecisionTree":
        return Pipeline([
            ("imp", SimpleImputer(strategy="median")),
            ("clf", DecisionTreeClassifier(max_depth=3, min_samples_leaf=80, class_weight="balanced", random_state=42)),
        ])
    if name == "RandomForest":
        return Pipeline([
            ("imp", SimpleImputer(strategy="median")),
            ("clf", RandomForestClassifier(
                n_estimators=200, max_depth=5, min_samples_leaf=40,
                class_weight="balanced_subsample", random_state=42, n_jobs=4,
            )),
        ])
    if name == "HistGradientBoosting":
        return HistGradientBoostingClassifier(
            max_iter=150, max_depth=3, min_samples_leaf=50, learning_rate=0.05,
            l2_regularization=5.0, class_weight="balanced", random_state=42,
        )
    if name == "XGBoost":
        return XGBClassifier(
            n_estimators=150, max_depth=3, learning_rate=0.04,
            subsample=0.8, colsample_bytree=0.7, min_child_weight=25,
            reg_lambda=5.0, scale_pos_weight=min(pos_weight, 25.0),
            eval_metric="logloss", random_state=42, n_jobs=4, verbosity=0,
        )
    if name == "CatBoost":
        return CatBoostClassifier(
            iterations=200, depth=4, learning_rate=0.04, l2_leaf_reg=8.0,
            auto_class_weights="Balanced", verbose=0, random_seed=42, thread_count=4,
            allow_writing_files=False,
        )
    raise ValueError(f"Unknown model: {name}")


def _train_oof_and_predict(name: str, feat_names: List[str], X_tr: np.ndarray, y_tr: np.ndarray, X_te: np.ndarray) -> Tuple[np.ndarray, np.ndarray]:
    """
    Fit 5-fold stratified OOF predictions strictly INSIDE X_tr to calibrate leak-free
    score quantiles for thresholds (5%..30%), then fit on full X_tr to score X_te.
    """
    pos = max(1, int(np.sum(y_tr)))
    neg = max(1, len(y_tr) - pos)
    pw = neg / pos

    oof = np.zeros(len(y_tr), dtype=np.float64)
    n_splits = min(5, pos)
    skf = StratifiedKFold(n_splits=max(2, n_splits), shuffle=True, random_state=42)
    for tr_i, va_i in skf.split(X_tr, y_tr):
        m = _make_model(name, feat_names, pw)
        m.fit(X_tr[tr_i], y_tr[tr_i])
        oof[va_i] = m.predict_proba(X_tr[va_i])[:, 1]

    m_full = _make_model(name, feat_names, pw)
    m_full.fit(X_tr, y_tr)
    p_te = m_full.predict_proba(X_te)[:, 1]
    return oof, p_te


def _matched_random_mc(
    pnls: np.ndarray,
    y_stop: np.ndarray,
    y_s4: np.ndarray,
    y_s5: np.ndarray,
    k_rem: int,
    n_mc: int = 500,
    seed: int = 42,
) -> Dict[str, float]:
    """Exact matched-rate random deletion Monte Carlo (deleting exactly k_rem trades uniformly at random)."""
    n = len(pnls)
    if k_rem <= 0 or k_rem >= n:
        net, pf, dd = _calc_pnl_stats(pnls if k_rem == 0 else np.array([]))
        return {
            "rand_net_mean": net, "rand_net_sd": 0.0, "rand_pf_mean": pf, "rand_dd_mean": dd,
            "rand_stop_rem_mean": float(np.sum(y_stop) if k_rem >= n else 0.0),
            "rand_s4_rem_mean": float(np.sum(y_s4) if k_rem >= n else 0.0),
            "rand_s5_rem_mean": float(np.sum(y_s5) if k_rem >= n else 0.0),
            "mc_nets": np.full(n_mc, net),
            "mc_stops": np.full(n_mc, float(np.sum(y_stop) if k_rem >= n else 0.0)),
        }
    rng = np.random.default_rng(seed)
    mc_nets = np.empty(n_mc, dtype=np.float64)
    mc_pfs = np.empty(n_mc, dtype=np.float64)
    mc_dds = np.empty(n_mc, dtype=np.float64)
    mc_stops = np.empty(n_mc, dtype=np.float64)
    mc_s4 = np.empty(n_mc, dtype=np.float64)
    mc_s5 = np.empty(n_mc, dtype=np.float64)
    all_idx = np.arange(n)
    for b in range(n_mc):
        rem_idx = rng.choice(all_idx, size=k_rem, replace=False)
        keep_mask = np.ones(n, dtype=bool)
        keep_mask[rem_idx] = False
        net, pf, dd = _calc_pnl_stats(pnls[keep_mask])
        mc_nets[b] = net
        mc_pfs[b] = pf
        mc_dds[b] = dd
        mc_stops[b] = float(np.sum(y_stop[rem_idx]))
        mc_s4[b] = float(np.sum(y_s4[rem_idx]))
        mc_s5[b] = float(np.sum(y_s5[rem_idx]))
    return {
        "rand_net_mean": float(np.mean(mc_nets)),
        "rand_net_sd": float(np.std(mc_nets, ddof=1)),
        "rand_pf_mean": float(np.mean(mc_pfs)),
        "rand_dd_mean": float(np.mean(mc_dds)),
        "rand_stop_rem_mean": float(np.mean(mc_stops)),
        "rand_s4_rem_mean": float(np.mean(mc_s4)),
        "rand_s5_rem_mean": float(np.mean(mc_s5)),
        "mc_nets": mc_nets,
        "mc_stops": mc_stops,
    }


def run_part4(file2_root: Path = FILE2_ROOT_DEFAULT, out_dir: Path = OUT_DIR_DEFAULT) -> Dict:
    out_dir.mkdir(parents=True, exist_ok=True)
    setups = load_canonical_5742_setups(file2_root)
    assert len(setups) == 5742

    # 1. Build strictly causal scale-invariant feature matrix & assert zero leakage!
    all_feat_keys = sorted(k for k in setups[0]["features"].keys() if k not in EXCLUDED_FEATURES)
    forbidden_exact = {
        item["ColumnOrGroup"].lower()
        for item in LEAKAGE_AUDIT_REGISTRY
        if item.get("StatusInPhase3Models", "").startswith("EXCLUDED")
    }
    for fk in all_feat_keys:
        assert fk.lower() not in forbidden_exact, f"Leakage violation: {fk} is forbidden!"
    print(f"[Part 4] Verified {len(all_feat_keys)} strictly pre-Order-1 scale-invariant features (0 leakage).")

    N = len(setups)
    X_all = np.array([[s["features"].get(k, np.nan) for k in all_feat_keys] for s in setups], dtype=np.float64)
    years = np.array([s["year"] for s in setups], dtype=np.int32)
    pnls = np.array([s["net_pnl"] for s in setups], dtype=np.float64)
    y_map = {
        "A_Step4Plus": np.array([s["y_step4"] for s in setups], dtype=np.int32),
        "B_Step5": np.array([s["y_step5"] for s in setups], dtype=np.int32),
        "C_Stop": np.array([s["y_stop"] for s in setups], dtype=np.int32),
    }

    # Verify strict causal fold boundary exclusions (trades opened before year Y but closed >= Jan 1 year Y)
    boundary_audit: Dict[int, Dict[str, int]] = {}
    fold_masks: Dict[int, Tuple[np.ndarray, np.ndarray]] = {}
    for y_test in TEST_YEARS:
        cutoff = datetime(y_test, 1, 1, 0, 0, 0)
        opened_before = np.array([s["entry_dt"] < cutoff for s in setups], dtype=bool)
        closed_before = np.array([s["close_dt"] < cutoff for s in setups], dtype=bool)
        tr_mask = opened_before & closed_before
        te_mask = (years == y_test)
        boundary_excluded = int(np.sum(opened_before & (~closed_before)))
        fold_masks[y_test] = (tr_mask, te_mask)
        boundary_audit[y_test] = {
            "train_closed_before_cutoff": int(np.sum(tr_mask)),
            "excluded_open_across_year_boundary": boundary_excluded,
            "test_setups": int(np.sum(te_mask)),
            "test_stops": int(np.sum(y_map["C_Stop"][te_mask])),
            "test_step4": int(np.sum(y_map["A_Step4Plus"][te_mask])),
        }
    print("[Part 4] Causal fold audit:", json.dumps(boundary_audit))

    # 2. Store OOS scores for EVERY SetupID x Target x Model AND train-calibrated thresholds
    oos_scores: Dict[Tuple[str, str], np.ndarray] = {
        (t, m): np.full(N, np.nan, dtype=np.float64) for t in TARGETS for m in MODEL_NAMES
    }
    # For each (target, model, y_test, q) store binary test removal decisions
    removed_flags: Dict[Tuple[str, str, int], np.ndarray] = {
        (t, m, q): np.zeros(N, dtype=bool) for t in TARGETS for m in MODEL_NAMES for q in THRESHOLDS
    }
    # Track yearly threshold cutoffs for full auditability
    yearly_rows: List[Dict] = []
    disc_rows: List[Dict] = []

    for t_name in TARGETS:
        y_all = y_map[t_name]
        print(f"[Part 4] Running expanding causal walk-forward for Target={t_name} (pos={int(np.sum(y_all))})...")
        for m_name in MODEL_NAMES:
            yr_aucs_val = []
            for y_test in TEST_YEARS:
                tr_mask, te_mask = fold_masks[y_test]
                X_tr, y_tr = X_all[tr_mask], y_all[tr_mask]
                X_te, y_te = X_all[te_mask], y_all[te_mask]

                oof_tr, p_te = _train_oof_and_predict(m_name, all_feat_keys, X_tr, y_tr, X_te)
                oos_scores[(t_name, m_name)][te_mask] = p_te

                roc_y, pr_y = _safe_auc(y_te, p_te)
                if y_test <= 2024 and not math.isnan(roc_y):
                    yr_aucs_val.append(roc_y)

                # Base unfiltered metrics for year y_test
                pnls_y = pnls[te_mask]
                st_y = y_map["C_Stop"][te_mask]
                s4_y = y_map["A_Step4Plus"][te_mask]
                s5_y = y_map["B_Step5"][te_mask]
                base_net, base_pf, base_dd = _calc_pnl_stats(pnls_y)

                for q in THRESHOLDS:
                    # Calibrate threshold STRICTLY on Training OOF quantiles (zero test peeking!)
                    tau = float(np.quantile(oof_tr, 1.0 - q / 100.0))
                    rem = p_te >= tau
                    removed_flags[(t_name, m_name, q)][te_mask] = rem

                    k_rem = int(np.sum(rem))
                    keep = ~rem
                    net_k, pf_k, dd_k = _calc_pnl_stats(pnls_y[keep])
                    rem_pnls = pnls_y[rem]
                    lost_profit = float(np.sum(rem_pnls[rem_pnls > 0]))
                    avoided_loss = float(-np.sum(rem_pnls[rem_pnls < 0]))
                    st_rem = int(np.sum(st_y[rem]))
                    s4_rem = int(np.sum(s4_y[rem]))
                    s5_rem = int(np.sum(s5_y[rem]))
                    t_rem = int(np.sum(y_te[rem]))
                    t_tot = int(np.sum(y_te))

                    prec = (t_rem / k_rem) if k_rem > 0 else np.nan
                    rec = (t_rem / t_tot) if t_tot > 0 else np.nan
                    base_rate = (t_tot / len(y_te)) if len(y_te) > 0 else np.nan
                    lift = (prec / base_rate) if (not math.isnan(prec) and base_rate and base_rate > 0) else np.nan

                    mc = _matched_random_mc(
                        pnls_y, st_y, s4_y, s5_y, k_rem, n_mc=500,
                        seed=1000 + y_test * 31 + q + MODEL_NAMES.index(m_name) * 7,
                    )
                    p_val_net = float(np.mean(mc["mc_nets"] >= net_k))
                    p_val_stop = float(np.mean(mc["mc_stops"] >= st_rem))

                    yearly_rows.append({
                        "EvaluationType": "ARITHMETIC_DELETION_NOT_MT5_BACKTEST",
                        "Target": t_name,
                        "Model": m_name,
                        "Period": str(y_test),
                        "PeriodGroup": "STRESS_2025" if y_test == 2025 else "OOS_VAL_2019_2024",
                        "TrainTargetRemovePct": q,
                        "TrainCalibratedThreshold": _fmt(tau, 5),
                        "TotalSetups": len(y_te),
                        "RemovedCount": k_rem,
                        "ActualRemovedPct": _fmt(100.0 * k_rem / len(y_te), 2),
                        "TargetTotal": t_tot,
                        "TargetIdentified": t_rem,
                        "PrecisionPct": _fmt(100.0 * prec if not math.isnan(prec) else np.nan, 2),
                        "RecallPct": _fmt(100.0 * rec if not math.isnan(rec) else np.nan, 2),
                        "Lift": _fmt(lift, 3),
                        "ROC_AUC": _fmt(roc_y, 4),
                        "PR_AUC": _fmt(pr_y, 4),
                        "StopsTotal": int(np.sum(st_y)),
                        "StopsRemoved": st_rem,
                        "Step4Total": int(np.sum(s4_y)),
                        "Step4Removed": s4_rem,
                        "Step5Total": int(np.sum(s5_y)),
                        "Step5Removed": s5_rem,
                        "ArithDel_LostProfit_USD": _fmt(lost_profit, 2),
                        "ArithDel_AvoidedLoss_USD": _fmt(avoided_loss, 2),
                        "ArithDel_BaseNetPnL_USD": _fmt(base_net, 2),
                        "ArithDel_NetPnL_USD": _fmt(net_k, 2),
                        "ArithDel_DeltaPnL_vs_Base_USD": _fmt(net_k - base_net, 2),
                        "ArithDel_BasePF": _fmt(base_pf, 3),
                        "ArithDel_PF": _fmt(pf_k, 3),
                        "ArithDel_BaseMaxDD_USD": _fmt(base_dd, 2),
                        "ArithDel_MaxDD_USD": _fmt(dd_k, 2),
                        "MatchedRand_NetPnL_USD": _fmt(mc["rand_net_mean"], 2),
                        "ArithDel_DeltaPnL_vs_Rand_USD": _fmt(net_k - mc["rand_net_mean"], 2),
                        "MatchedRand_StopsRemoved": _fmt(mc["rand_stop_rem_mean"], 2),
                        "MatchedRand_PF": _fmt(mc["rand_pf_mean"], 3),
                        "MatchedRand_MaxDD_USD": _fmt(mc["rand_dd_mean"], 2),
                        "Emp_pVal_NetPnL_vs_Rand": _fmt(p_val_net, 4),
                        "Emp_pVal_Stops_vs_Rand": _fmt(p_val_stop, 4),
                    })

            # Aggregate OOS 2019–2024 (primary validation) AND OOS 2019–2025 (combined)
            for agg_label, mask_agg in [
                ("OOS_2019_2024_AGG", (years >= 2019) & (years <= 2024)),
                ("OOS_2019_2025_ALL", years >= 2019),
            ]:
                p_agg = oos_scores[(t_name, m_name)][mask_agg]
                y_agg = y_all[mask_agg]
                roc_a, pr_a = _safe_auc(y_agg, p_agg)
                r_lo, r_hi, p_lo, p_hi = _bootstrap_auc_ci(y_agg, p_agg, n_boot=300, seed=42)

                if agg_label == "OOS_2019_2024_AGG":
                    p_25 = oos_scores[(t_name, m_name)][years == 2025]
                    y_25 = y_all[years == 2025]
                    roc_25, pr_25 = _safe_auc(y_25, p_25)
                    disc_rows.append({
                        "Target": t_name,
                        "Model": m_name,
                        "OOS19_24_N": int(np.sum(mask_agg)),
                        "OOS19_24_Pos": int(np.sum(y_agg)),
                        "OOS19_24_BaseRatePct": _fmt(100.0 * np.mean(y_agg), 2),
                        "OOS19_24_ROC_AUC": _fmt(roc_a, 4),
                        "OOS19_24_ROC_CI95_Low": _fmt(r_lo, 4),
                        "OOS19_24_ROC_CI95_High": _fmt(r_hi, 4),
                        "OOS19_24_PR_AUC": _fmt(pr_a, 4),
                        "OOS19_24_PR_CI95_Low": _fmt(p_lo, 4),
                        "OOS19_24_PR_CI95_High": _fmt(p_hi, 4),
                        "OOS19_24_YearsAUC_Gt050": sum(1 for v in yr_aucs_val if v > 0.50),
                        "OOS19_24_AnnualAUC_Min": _fmt(min(yr_aucs_val) if yr_aucs_val else np.nan, 4),
                        "OOS19_24_AnnualAUC_Max": _fmt(max(yr_aucs_val) if yr_aucs_val else np.nan, 4),
                        "Stress25_N": int(np.sum(years == 2025)),
                        "Stress25_Pos": int(np.sum(y_25)),
                        "Stress25_ROC_AUC": _fmt(roc_25, 4),
                        "Stress25_PR_AUC": _fmt(pr_25, 4),
                    })

                pnls_a = pnls[mask_agg]
                st_a = y_map["C_Stop"][mask_agg]
                s4_a = y_map["A_Step4Plus"][mask_agg]
                s5_a = y_map["B_Step5"][mask_agg]
                base_net, base_pf, base_dd = _calc_pnl_stats(pnls_a)

                for q in THRESHOLDS:
                    rem = removed_flags[(t_name, m_name, q)][mask_agg]
                    k_rem = int(np.sum(rem))
                    keep = ~rem
                    net_k, pf_k, dd_k = _calc_pnl_stats(pnls_a[keep])
                    rem_pnls = pnls_a[rem]
                    lost_profit = float(np.sum(rem_pnls[rem_pnls > 0]))
                    avoided_loss = float(-np.sum(rem_pnls[rem_pnls < 0]))
                    st_rem = int(np.sum(st_a[rem]))
                    s4_rem = int(np.sum(s4_a[rem]))
                    s5_rem = int(np.sum(s5_a[rem]))
                    t_rem = int(np.sum(y_agg[rem]))
                    t_tot = int(np.sum(y_agg))
                    prec = (t_rem / k_rem) if k_rem > 0 else np.nan
                    rec = (t_rem / t_tot) if t_tot > 0 else np.nan
                    lift = (prec / np.mean(y_agg)) if (not math.isnan(prec) and np.mean(y_agg) > 0) else np.nan

                    mc = _matched_random_mc(
                        pnls_a, st_a, s4_a, s5_a, k_rem, n_mc=500,
                        seed=7000 + q * 17 + MODEL_NAMES.index(m_name) * 13 + (0 if agg_label == "OOS_2019_2024_AGG" else 1),
                    )
                    p_val_net = float(np.mean(mc["mc_nets"] >= net_k))
                    p_val_stop = float(np.mean(mc["mc_stops"] >= st_rem))

                    # Year-by-year outperformance count vs matched random in 2019-2024
                    sub_yrs = [
                        r for r in yearly_rows
                        if r["Target"] == t_name and r["Model"] == m_name
                        and r["TrainTargetRemovePct"] == q and r["PeriodGroup"] == "OOS_VAL_2019_2024"
                    ]
                    yrs_beat_rand = sum(1 for r in sub_yrs if float(r["ArithDel_DeltaPnL_vs_Rand_USD"]) > 0)

                    yearly_rows.append({
                        "EvaluationType": "ARITHMETIC_DELETION_NOT_MT5_BACKTEST",
                        "Target": t_name,
                        "Model": m_name,
                        "Period": agg_label,
                        "PeriodGroup": agg_label,
                        "TrainTargetRemovePct": q,
                        "TrainCalibratedThreshold": f"PER_YEAR_CAUSAL({yrs_beat_rand}/6_yrs_beat_rand)",
                        "TotalSetups": len(y_agg),
                        "RemovedCount": k_rem,
                        "ActualRemovedPct": _fmt(100.0 * k_rem / len(y_agg), 2),
                        "TargetTotal": t_tot,
                        "TargetIdentified": t_rem,
                        "PrecisionPct": _fmt(100.0 * prec if not math.isnan(prec) else np.nan, 2),
                        "RecallPct": _fmt(100.0 * rec if not math.isnan(rec) else np.nan, 2),
                        "Lift": _fmt(lift, 3),
                        "ROC_AUC": _fmt(roc_a, 4),
                        "PR_AUC": _fmt(pr_a, 4),
                        "StopsTotal": int(np.sum(st_a)),
                        "StopsRemoved": st_rem,
                        "Step4Total": int(np.sum(s4_a)),
                        "Step4Removed": s4_rem,
                        "Step5Total": int(np.sum(s5_a)),
                        "Step5Removed": s5_rem,
                        "ArithDel_LostProfit_USD": _fmt(lost_profit, 2),
                        "ArithDel_AvoidedLoss_USD": _fmt(avoided_loss, 2),
                        "ArithDel_BaseNetPnL_USD": _fmt(base_net, 2),
                        "ArithDel_NetPnL_USD": _fmt(net_k, 2),
                        "ArithDel_DeltaPnL_vs_Base_USD": _fmt(net_k - base_net, 2),
                        "ArithDel_BasePF": _fmt(base_pf, 3),
                        "ArithDel_PF": _fmt(pf_k, 3),
                        "ArithDel_BaseMaxDD_USD": _fmt(base_dd, 2),
                        "ArithDel_MaxDD_USD": _fmt(dd_k, 2),
                        "MatchedRand_NetPnL_USD": _fmt(mc["rand_net_mean"], 2),
                        "ArithDel_DeltaPnL_vs_Rand_USD": _fmt(net_k - mc["rand_net_mean"], 2),
                        "MatchedRand_StopsRemoved": _fmt(mc["rand_stop_rem_mean"], 2),
                        "MatchedRand_PF": _fmt(mc["rand_pf_mean"], 3),
                        "MatchedRand_MaxDD_USD": _fmt(mc["rand_dd_mean"], 2),
                        "Emp_pVal_NetPnL_vs_Rand": _fmt(p_val_net, 4),
                        "Emp_pVal_Stops_vs_Rand": _fmt(p_val_stop, 4),
                    })

    write_csv(out_dir / "yearly_walkforward_results.csv", yearly_rows)
    write_csv(out_dir / "model_discrimination_summary.csv", disc_rows)

    # 3. Export per-SetupID Model Scores CSV (ALL 5,742 setups)
    score_rows: List[Dict] = []
    for i, s in enumerate(setups):
        yr = s["year"]
        split_lbl = (
            "INITIAL_TRAIN_2014_2018_NO_OOS_SCORE"
            if yr <= 2018
            else ("OOS_STRESS_2025" if yr >= 2025 else "OOS_WALKFORWARD_VAL_2019_2024")
        )
        row = {
            "SetupID": s["setup_id"],
            "SignalID": s["signal_id"],
            "Direction": s["direction"],
            "EntryTime": s["entry_time"],
            "CloseTime": s["close_time"],
            "EntryYear": yr,
            "WF_Split": split_lbl,
            "MaxStep": s["max_step"],
            "CloseReason": s["close_reason"],
            "FinalProfit_USD": _fmt(s["net_pnl"], 2),
            "TargetA_Step4Plus": s["y_step4"],
            "TargetB_Step5": s["y_step5"],
            "TargetC_Stop": s["y_stop"],
        }
        for t_name in TARGETS:
            for m_name in MODEL_NAMES:
                sc = oos_scores[(t_name, m_name)][i]
                row[f"Score_{t_name}_{m_name}"] = _fmt(sc, 5)
        # Also include recommended top-model 20% removal flag for Target A (CatBoost & LogisticRegression)
        row["Flag_A_Logistic_Top20Pct"] = int(removed_flags[("A_Step4Plus", "LogisticRegression", 20)][i]) if yr >= 2019 else ""
        row["Flag_A_CatBoost_Top20Pct"] = int(removed_flags[("A_Step4Plus", "CatBoost", 20)][i]) if yr >= 2019 else ""
        row["Flag_A_SimpleRule_Top20Pct"] = int(removed_flags[("A_Step4Plus", "SimpleRule", 20)][i]) if yr >= 2019 else ""
        score_rows.append(row)
    write_csv(out_dir / "setup_model_scores_5742.csv", score_rows)

    # 4. Evaluate Interpretable Executable Causal Pre-Order-1 Rule Filters + Rank Best & Worst Filters
    #    (Evaluated strictly out-of-sample on 2019–2024 AND 2025 stress vs Matched-Rate Random!)
    rule_specs = [
        ("RULE_01_NoNewsVolSpike_M1ATRRegime_GE2.0", "Skip if M1_ATRRegime >= 2.0 (vol-spike chase)", lambda f: (not math.isnan(f["M1_atr_regime"])) and f["M1_atr_regime"] >= 2.0),
        ("RULE_02_NoExtremeCounterStack_EMAsAg_GE20of24", "Skip if EMAsAgainst >= 20/24 (83.3% full-stack fade)", lambda f: (not math.isnan(f["emas_against_ratio_24"])) and f["emas_against_ratio_24"] >= (20.0 / 24.0)),
        ("RULE_03_NoCounterH4Momentum_H4ROC10_LT_-1.0", "Skip if H4_ROC10_Aligned < -1.0 ATR", lambda f: (not math.isnan(f["H4_roc10_aligned"])) and f["H4_roc10_aligned"] < -1.0),
        ("RULE_04_NoStrongAdverseH1DI_H1DI_LT_-15", "Skip if H1_DI_Aligned < -15", lambda f: (not math.isnan(f["H1_di_aligned"])) and f["H1_di_aligned"] < -15.0),
        ("RULE_05_NoGannZeroOrOne_GannAligned_LE1of6", "Skip if Gann aligned <= 1/6 timeframes", lambda f: f["gann_aligned_count"] <= 1.0),
        ("RULE_06_Composite_CounterTrendAndSpike", "Skip if (EMAsAg>=20/24 AND H4_ROC10<-0.5) OR M1_ATRRegime>=2.5", lambda f: ((not math.isnan(f["emas_against_ratio_24"])) and f["emas_against_ratio_24"] >= (20.0 / 24.0) and (not math.isnan(f["H4_roc10_aligned"])) and f["H4_roc10_aligned"] < -0.5) or ((not math.isnan(f["M1_atr_regime"])) and f["M1_atr_regime"] >= 2.5)),
        ("RULE_07_StrictMTFGannHarmony_KeepGannGE4", "Skip if Gann aligned <= 3/6 (keep only >=4/6)", lambda f: f["gann_aligned_count"] <= 3.0),
        ("RULE_08_NoHighM15ADX_CounterTrend", "Skip if M15_ADX >= 35 AND H1_DI_Aligned < -10", lambda f: (not math.isnan(f["M15_adx"])) and f["M15_adx"] >= 35.0 and (not math.isnan(f["H1_di_aligned"])) and f["H1_di_aligned"] < -10.0),
        ("RULE_09_AntiFilter_SkipExactMatch_NEGATIVE_CONTROL", "BAD FILTER TEST: Skip TradingPatternExactMatch == 1", lambda f: f["is_exact_match"] == 1.0),
        ("RULE_10_AntiFilter_SkipLowRSISpread_LT5", "BAD/WEAK FILTER TEST: Skip RSISpread < 5", lambda f: (not math.isnan(f["rsi_spread"])) and f["rsi_spread"] < 5.0),
        ("RULE_11_AntiFilter_SkipAsiaSession", "SESSION TEST: Skip Asia session (00-07)", lambda f: f["is_asia"] == 1.0),
        ("RULE_12_AntiFilter_SkipNYSession", "SESSION TEST: Skip New York session", lambda f: f["is_newyork"] == 1.0),
        ("RULE_13_StructuralRiskGuard_ATRD_GE4USD", "NON-SCALE-INVARIANT RISK GUARD (2025): Skip if Ladder D >= $4.00/oz (-75D <= -$300)", lambda f: (not math.isnan(f["atr_distance_usd"])) and f["atr_distance_usd"] >= 4.0),
    ]

    filter_table: List[Dict] = []
    m19_24 = (years >= 2019) & (years <= 2024)
    m25 = (years == 2025)
    base19_net, base19_pf, base19_dd = _calc_pnl_stats(pnls[m19_24])
    base25_net, base25_pf, base25_dd = _calc_pnl_stats(pnls[m25])

    for fid, desc, fn in rule_specs:
        rem_all = np.array([bool(fn(s["features"])) for s in setups], dtype=bool)
        rem19 = rem_all[m19_24]
        k19 = int(np.sum(rem19))
        net19, pf19, dd19 = _calc_pnl_stats(pnls[m19_24][~rem19])
        st19_rem = int(np.sum(y_map["C_Stop"][m19_24][rem19]))
        s419_rem = int(np.sum(y_map["A_Step4Plus"][m19_24][rem19]))
        mc19 = _matched_random_mc(pnls[m19_24], y_map["C_Stop"][m19_24], y_map["A_Step4Plus"][m19_24], y_map["B_Step5"][m19_24], k19, n_mc=500, seed=9001)
        p_net19 = float(np.mean(mc19["mc_nets"] >= net19))
        p_st19 = float(np.mean(mc19["mc_stops"] >= st19_rem))

        # Annual consistency 2019..2024 vs matched random expectation (approx k_y/n_y * (-base_net_y))
        yrs_pos = 0
        for yv in range(2019, 2025):
            ym = (years == yv)
            ry = rem_all[ym]
            if np.sum(ry) == 0:
                continue
            saved_y = float(-np.sum(pnls[ym][ry]))
            exp_rand_saved = float(-np.mean(pnls[ym])) * int(np.sum(ry))
            if saved_y > exp_rand_saved:
                yrs_pos += 1

        rem25 = rem_all[m25]
        net25, pf25, dd25 = _calc_pnl_stats(pnls[m25][~rem25])
        st25_rem = int(np.sum(y_map["C_Stop"][m25][rem25]))

        filter_table.append({
            "FilterID": fid,
            "FilterType": "EXPLICIT_CAUSAL_RULE",
            "Description": desc,
            "EvaluationType": "ARITHMETIC_DELETION_NOT_MT5_BACKTEST",
            "OOS19_24_RemovedN": k19,
            "OOS19_24_RemovedPct": _fmt(100.0 * k19 / int(np.sum(m19_24)), 2),
            "OOS19_24_StopsRemoved": st19_rem,
            "OOS19_24_StopsTotal": int(np.sum(y_map["C_Stop"][m19_24])),
            "OOS19_24_Step4Removed": s419_rem,
            "OOS19_24_ArithDel_NetPnL": _fmt(net19, 2),
            "OOS19_24_DeltaPnL_vs_Base": _fmt(net19 - base19_net, 2),
            "OOS19_24_DeltaPnL_vs_Rand": _fmt(net19 - mc19["rand_net_mean"], 2),
            "OOS19_24_ArithDel_PF": _fmt(pf19, 3),
            "OOS19_24_ArithDel_MaxDD": _fmt(dd19, 2),
            "OOS19_24_pVal_Net_vs_Rand": _fmt(p_net19, 4),
            "OOS19_24_pVal_Stop_vs_Rand": _fmt(p_st19, 4),
            "OOS19_24_YearsBeatRand": f"{yrs_pos}/6",
            "Stress25_RemovedPct": _fmt(100.0 * int(np.sum(rem25)) / int(np.sum(m25)), 2),
            "Stress25_StopsRemoved": st25_rem,
            "Stress25_StopsTotal": int(np.sum(y_map["C_Stop"][m25])),
            "Stress25_ArithDel_NetPnL": _fmt(net25, 2),
            "Stress25_DeltaPnL_vs_Base": _fmt(net25 - base25_net, 2),
        })

    # Add best & worst ML Walk-Forward filters (q in 10%, 20%, 30% on OOS 2019-2024)
    for r in yearly_rows:
        if r["Period"] == "OOS_2019_2024_AGG" and r["TrainTargetRemovePct"] in (10, 20, 30):
            # Look up matching 2025 stress row
            r25 = next(
                x for x in yearly_rows
                if x["Target"] == r["Target"] and x["Model"] == r["Model"]
                and x["TrainTargetRemovePct"] == r["TrainTargetRemovePct"] and x["Period"] == "2025"
            )
            filter_table.append({
                "FilterID": f"ML_{r['Target']}_{r['Model']}_Top{r['TrainTargetRemovePct']}Pct",
                "FilterType": "WALKFORWARD_ML_MODEL",
                "Description": f"Causal expanding WF {r['Model']} predicting {r['Target']} @ train top-{r['TrainTargetRemovePct']}% cutoff",
                "EvaluationType": "ARITHMETIC_DELETION_NOT_MT5_BACKTEST",
                "OOS19_24_RemovedN": r["RemovedCount"],
                "OOS19_24_RemovedPct": r["ActualRemovedPct"],
                "OOS19_24_StopsRemoved": r["StopsRemoved"],
                "OOS19_24_StopsTotal": r["StopsTotal"],
                "OOS19_24_Step4Removed": r["Step4Removed"],
                "OOS19_24_ArithDel_NetPnL": r["ArithDel_NetPnL_USD"],
                "OOS19_24_DeltaPnL_vs_Base": r["ArithDel_DeltaPnL_vs_Base_USD"],
                "OOS19_24_DeltaPnL_vs_Rand": r["ArithDel_DeltaPnL_vs_Rand_USD"],
                "OOS19_24_ArithDel_PF": r["ArithDel_PF"],
                "OOS19_24_ArithDel_MaxDD": r["ArithDel_MaxDD_USD"],
                "OOS19_24_pVal_Net_vs_Rand": r["Emp_pVal_NetPnL_vs_Rand"],
                "OOS19_24_pVal_Stop_vs_Rand": r["Emp_pVal_Stops_vs_Rand"],
                "OOS19_24_YearsBeatRand": r["TrainCalibratedThreshold"],
                "Stress25_RemovedPct": r25["ActualRemovedPct"],
                "Stress25_StopsRemoved": r25["StopsRemoved"],
                "Stress25_StopsTotal": r25["StopsTotal"],
                "Stress25_ArithDel_NetPnL": r25["ArithDel_NetPnL_USD"],
                "Stress25_DeltaPnL_vs_Base": r25["ArithDel_DeltaPnL_vs_Base_USD"],
            })

    filter_table.sort(key=lambda x: -float(x["OOS19_24_DeltaPnL_vs_Rand"]))
    write_csv(out_dir / "best_and_worst_filters.csv", filter_table)

    summary = {
        "n_setups": N,
        "n_scale_invariant_features": len(all_feat_keys),
        "feature_names": all_feat_keys,
        "causal_fold_boundary_audit": boundary_audit,
        "unfiltered_baselines": {
            "OOS_2019_2024": {"N": int(np.sum(m19_24)), "NetPnL": round(base19_net, 2), "PF": round(base19_pf, 3), "MaxDD": round(base19_dd, 2), "Stops": int(np.sum(y_map["C_Stop"][m19_24]))},
            "Stress_2025": {"N": int(np.sum(m25)), "NetPnL": round(base25_net, 2), "PF": round(base25_pf, 3), "MaxDD": round(base25_dd, 2), "Stops": int(np.sum(y_map["C_Stop"][m25]))},
        },
        "discrimination_summary": disc_rows,
        "top8_best_filters_oos19_24": filter_table[:8],
        "bottom5_worst_filters_oos19_24": filter_table[-5:],
    }
    with open(out_dir / "part4_risk_prediction_summary.json", "w", encoding="utf-8") as jf:
        json.dump(summary, jf, indent=2)
    return summary


def main() -> int:
    verify_mq5_untouched()
    ap = argparse.ArgumentParser()
    ap.add_argument("--file2-root", type=Path, default=FILE2_ROOT_DEFAULT)
    ap.add_argument("--out-dir", type=Path, default=OUT_DIR_DEFAULT)
    args = ap.parse_args()
    s = run_part4(args.file2_root, args.out_dir)
    print(json.dumps({
        "n_features": s["n_scale_invariant_features"],
        "unfiltered_baselines": s["unfiltered_baselines"],
        "discrimination_top": [
            {k: r[k] for k in ("Target", "Model", "OOS19_24_ROC_AUC", "OOS19_24_ROC_CI95_Low", "OOS19_24_ROC_CI95_High", "OOS19_24_PR_AUC", "OOS19_24_YearsAUC_Gt050", "Stress25_ROC_AUC")}
            for r in s["discrimination_summary"]
        ],
        "top5_filters": [
            {k: r[k] for k in ("FilterID", "OOS19_24_RemovedPct", "OOS19_24_StopsRemoved", "OOS19_24_ArithDel_NetPnL", "OOS19_24_DeltaPnL_vs_Rand", "OOS19_24_pVal_Net_vs_Rand", "OOS19_24_pVal_Stop_vs_Rand", "Stress25_ArithDel_NetPnL")}
            for r in s["top8_best_filters_oos19_24"][:5]
        ],
        "worst3_filters": [
            {k: r[k] for k in ("FilterID", "OOS19_24_RemovedPct", "OOS19_24_ArithDel_NetPnL", "OOS19_24_DeltaPnL_vs_Rand", "OOS19_24_pVal_Net_vs_Rand")}
            for r in s["bottom5_worst_filters_oos19_24"][-3:]
        ],
    }, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
