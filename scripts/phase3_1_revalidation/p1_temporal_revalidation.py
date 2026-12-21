#!/usr/bin/env python3
"""
Phase 3.1 — P1: Temporal Model Revalidation, 91-Feature MQ5 Origin Audit,
                Reviewer 4-Figure Reproduction, 3-Regime Comparison,
                Multiple Testing Correction (126 combos, Phipson-Smyth p=(k+1)/(B+1)),
                and 2025 ACCOUNT_STOP vs BROKER_STOP_OUT Breakdown (Items 5–10).

Pinned runtime note: scikit-learn==1.8.0 reproduces Phase 3 HistGB figures bit-for-bit.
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
import sklearn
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

from scripts.phase3_1_revalidation.common import (
    FILE2_ROOT_DEFAULT,
    OUT_DIR_DEFAULT,
    TFS_5,
    bh_fdr,
    bonferroni,
    calc_pnl_stats,
    empirical_mc_p,
    fmt,
    holm_bonferroni,
    load_verified_5742_setups,
    read_csv_skip_sep,
    verify_mq5_untouched,
    write_csv,
    write_json,
)

TARGETS = {
    "A_Step4Plus": "y_step4",
    "B_Step5": "y_step5",
    "C_Stop": "y_stop",
}
THRESHOLDS = [5, 10, 15, 20, 25, 30]
VAL_YEARS = [2019, 2020, 2021, 2022, 2023, 2024]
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
EXCLUDED_FEATURES = {"atr_distance_usd"}


def build_91_feature_origin_audit(setups: List[Dict]) -> Tuple[List[Dict], List[str], List[str], List[str]]:
    """
    Item 7: Line-by-line MQ5 provenance audit of ALL 91 features from Phase 3 against 4bf0b86.
    Returns (audit_rows, tier1_strict_pre_order_25, tier2_shift1_no_spread_90, tier3_phase3_91).
    """
    # Empirical checks directly on File2 data
    n_total = len(setups)
    n_m1_eq_sig = sum(1 for s in setups if s["rx_feat"].get("M1_BarTime") == s["rx_feat"].get("SignalTime"))
    n_sp_diff = sum(
        1 for s in setups
        if abs(float(s["rx_feat"]["SpreadPoints"]) - float(s["rx_feat"]["SpreadEntry"])) > 1e-6
    )

    # Exact MQ5 provenance mapping for all 91 features
    tds_pre = {
        "is_buy": ("TDS:Side", "ReferenceHandleSignal / ReferenceRecordTradingSignalObservational", "4bf0b86:L21170..L21235"),
        "pivot_scale_ord": ("TDS:PivotScale", "ReferenceHandleSignal", "4bf0b86:L21182"),
        "is_exact_match": ("TDS:TradingPatternExactMatch", "ME_ResolveCandidateMatchOnBar", "4bf0b86:L21221..L21222"),
        "span_log": ("TDS:Span", "ReferenceRecordTradingSignalObservational", "4bf0b86:L21119"),
        "gap_symmetry": ("TDS:GapSymmetry", "ReferenceRecordTradingSignalObservational", "4bf0b86:L21132"),
        "price_spread_atr14": ("TDS:PriceSpreadATR14", "ReferenceRecordTradingSignalObservational", "4bf0b86:L21124"),
        "rsi_spread": ("TDS:RSISpread", "ReferenceRecordTradingSignalObservational", "4bf0b86:L21126"),
        "min_prom_atr14": ("TDS:MinPromATR14", "ReferenceRecordTradingSignalObservational", "4bf0b86:L21130..L21131"),
        "p3_rsi_aligned": ("TDS:P3RSI", "ReferenceRecordTradingSignalObservational", "4bf0b86:L21123"),
        "atr_distance_pct": ("RX:ATRDistance / TDS:SignalBarClose", "OpenReferenceTrade -> ReferenceStepDistance()", "4bf0b86:L20496,L22241,L24576"),
    }
    snap_pre = {
        "entry_hour_sin": ("RX:EntryHour (copied from g_current_snapshot)", "OpenReferenceTrade -> CaptureEntrySnapshot -> Fill_TimeContext", "4bf0b86:L22244,L25061,L16306"),
        "entry_hour_cos": ("RX:EntryHour (copied from g_current_snapshot)", "OpenReferenceTrade -> CaptureEntrySnapshot -> Fill_TimeContext", "4bf0b86:L22244,L25061,L16306"),
        "is_london": ("RX:IsLondon (copied from g_current_snapshot)", "OpenReferenceTrade -> CaptureEntrySnapshot -> Fill_TimeContext", "4bf0b86:L22244,L25096,L16312"),
        "is_newyork": ("RX:IsNewYork (copied from g_current_snapshot)", "OpenReferenceTrade -> CaptureEntrySnapshot -> Fill_TimeContext", "4bf0b86:L22244,L25097,L16313"),
        "is_asia": ("RX:IsAsia (copied from g_current_snapshot)", "OpenReferenceTrade -> CaptureEntrySnapshot -> Fill_TimeContext", "4bf0b86:L22244,L25098,L16314"),
        "is_overlap": ("RX:IsOverlap (copied from g_current_snapshot)", "OpenReferenceTrade -> CaptureEntrySnapshot -> Fill_TimeContext", "4bf0b86:L22244,L25099,L16315"),
        "signal_clv_aligned": ("RX:SignalCLV (copied from g_current_snapshot)", "OpenReferenceTrade -> CaptureEntrySnapshot -> Fill_PriceAction", "4bf0b86:L22244,L25120,L16328"),
        "candle_atr_norm": ("RX:CandleATRNorm (copied from g_current_snapshot)", "OpenReferenceTrade -> CaptureEntrySnapshot -> Fill_PriceAction", "4bf0b86:L22244,L25123,L16330"),
    }
    gann_pre = {
        "gann_aligned_count": ("GannSignal:PrimaryFanBullish (M1..H4)", "GannResearchExportAtSignal (strictly <= asof_time)", "4bf0b86:L58271..L58325"),
        "gann_above1x1_aligned_count": ("GannSignal:Above1x1 (M1..H4)", "GannResearchExportAtSignal (strictly <= asof_time)", "4bf0b86:L58271..L58325"),
    }
    for tf in TFS_5:
        gann_pre[f"{tf}_gann_dist_aligned"] = (
            f"GannSignal:{tf}_SignedDistance1x1ATR",
            "GannResearchExportAtSignal (strictly <= asof_time)",
            "4bf0b86:L58271..L58325",
        )

    rx_fill_shift1_meta = {
        "counter_m1_ema200_pre": ("TDS:SignalBarClose vs RX:M1_EMA200", "RX_CaptureStep1Snapshot (shift=1)", "4bf0b86:L16144,L24543"),
        "emas_against_ratio_24": ("TDS:SignalBarClose vs RX:M1..H4 EMA20..200", "RX_CaptureStep1Snapshot (shift=1)", "4bf0b86:L16141..L16144,L24543"),
        "mtf_ema200_align": ("RX:MTFEMA200Align", "RX_CaptureStep1Snapshot (shift=1)", "4bf0b86:L16220,L24543"),
        "mtf_di_align": ("RX:MTFDIAlign", "RX_CaptureStep1Snapshot (shift=1)", "4bf0b86:L16221,L24543"),
        "trend_against_count": ("RX:TrendAgainstCount", "RX_CaptureStep1Snapshot (shift=1)", "4bf0b86:L16229,L24543"),
        "trend_with_count": ("RX:TrendWithCount", "RX_CaptureStep1Snapshot (shift=1)", "4bf0b86:L16228,L24543"),
        "di_against_count": ("RX:DI_AgainstCount", "RX_CaptureStep1Snapshot (shift=1)", "4bf0b86:L16236,L24543"),
        "di_with_count": ("RX:DI_WithCount", "RX_CaptureStep1Snapshot (shift=1)", "4bf0b86:L16235,L24543"),
        "h1_candle_dir_aligned": ("RX:H1_EntryCandleDir", "RX_CaptureStep1Snapshot (H1 shift=1)", "4bf0b86:L16289..L16298,L24543"),
        "h4_candle_dir_aligned": ("RX:H4_EntryCandleDir", "RX_CaptureStep1Snapshot (H4 shift=1)", "4bf0b86:L16289..L16299,L24543"),
    }
    tf_line_map = {
        "atr_pct": ("{tf}_ATR / SignalBarClose", "4bf0b86:L16138,L24543"),
        "adx": ("{tf}_ADX", "4bf0b86:L16136,L24543"),
        "adx_slope5": ("{tf}_ADXSlope5", "4bf0b86:L16175,L24543"),
        "di_aligned": ("{tf}_DI_Aligned", "4bf0b86:L16192,L24543"),
        "rsi_aligned": ("{tf}_RSI", "4bf0b86:L16135,L24543"),
        "cci_aligned": ("{tf}_CCI", "4bf0b86:L16137,L24543"),
        "ema200_dist_aligned": ("{tf}_EMA200DistATR", "4bf0b86:L16164,L24543"),
        "atr_regime": ("{tf}_ATRRegime", "4bf0b86:L16176,L24543"),
        "roc10_aligned": ("{tf}_ROC10_ATR", "4bf0b86:L16197,L24543"),
        "bb_width_atr": ("{tf}_BB_Width_ATR", "4bf0b86:L16209,L24543"),
        "bb_pos_aligned": ("{tf}_BB_Position", "4bf0b86:L16210,L24543"),
    }
    for tf in TFS_5:
        for suffix, (col_tpl, lines) in tf_line_map.items():
            rx_fill_shift1_meta[f"{tf}_{suffix}"] = (
                f"RX:{col_tpl.format(tf=tf)}",
                "RX_CaptureStep1Snapshot (shift=1 closed bar)",
                lines,
            )

    all_91 = sorted(k for k in setups[0]["features"].keys() if k not in EXCLUDED_FEATURES)
    assert len(all_91) == 91, f"Expected 91 features, got {len(all_91)}"

    audit_rows: List[Dict] = []
    tier1_strict_pre: List[str] = []
    tier2_shift1_no_spread: List[str] = []

    for feat in all_91:
        if feat in tds_pre:
            src_col, fn, lns = tds_pre[feat]
            origin_cls = "AVAILABLE_BEFORE_ORDERSEND"
            prod_elig = "YES_TIER1_STRICT_PRE_ORDERSEND"
            tier1_strict_pre.append(feat)
            tier2_shift1_no_spread.append(feat)
            note = "Captured strictly before PlaceEntry() in ReferenceHandleSignal/OpenReferenceTrade."
        elif feat in snap_pre:
            src_col, fn, lns = snap_pre[feat]
            origin_cls = "AVAILABLE_BEFORE_ORDERSEND"
            prod_elig = "YES_TIER1_STRICT_PRE_ORDERSEND"
            tier1_strict_pre.append(feat)
            tier2_shift1_no_spread.append(feat)
            note = "Captured in CaptureEntrySnapshot BEFORE PlaceEntry() (L22244) and copied verbatim to RX_Features."
        elif feat in gann_pre:
            src_col, fn, lns = gann_pre[feat]
            origin_cls = "AVAILABLE_BEFORE_ORDERSEND"
            prod_elig = "YES_TIER1_STRICT_PRE_ORDERSEND"
            tier1_strict_pre.append(feat)
            tier2_shift1_no_spread.append(feat)
            note = "GannResearchExportAtSignal explicitly truncates all bars <= asof_time (bar.time+59s, before execution tick)."
        elif feat == "spread_to_ladder_d":
            src_col = "RX:SpreadToLadderD = (SpreadPoints * _Point) / ATRDistance"
            fn = "RX_CaptureStep1Snapshot (AFTER PlaceEntry inside ReferenceSyncFirstFill)"
            lns = "4bf0b86:L16072..L16073,L16241,L24543"
            origin_cls = "AVAILABLE_ONLY_AT_FILL"
            prod_elig = "NO_EXCLUDED_FILL_TICK_AND_1_OVER_D_PROXY"
            note = (
                f"CRITICAL: Read via SymbolInfoTick AFTER PlaceEntry(); differs from pre-OrderSend SpreadEntry on "
                f"{n_sp_diff}/{n_total} ({100*n_sp_diff/n_total:.2f}%) rows AND embeds raw USD 1/D non-stationary scale proxy."
            )
        elif feat in rx_fill_shift1_meta:
            src_col, fn, lns = rx_fill_shift1_meta[feat]
            origin_cls = "AVAILABLE_ONLY_AT_FILL"
            prod_elig = "TIER2_RESEARCH_ONLY_REQUIRES_PRE_ORDER_REFACTOR"
            tier2_shift1_no_spread.append(feat)
            note = (
                f"Code-origin in 4bf0b86 is RX_CaptureStep1Snapshot (AFTER PlaceEntry at L24543). Uses closed bar shift=1 "
                f"(M1_BarTime==SignalTime on {n_m1_eq_sig}/{n_total}=100.0% tester rows), so implementable pre-OrderSend "
                f"ONLY after moving capture before PlaceEntry() in MQ5; EXCLUDED from Tier 1 strict pre-OrderSend model."
            )
        else:
            src_col, fn, lns = ("UNKNOWN", "UNKNOWN", "UNKNOWN")
            origin_cls = "UNKNOWN"
            prod_elig = "NO_EXCLUDED_UNKNOWN"
            note = "Unverified provenance."

        audit_rows.append({
            "FeatureName": feat,
            "SourceColumn": src_col,
            "MQ5_Function": fn,
            "MQ5_Lines_4bf0b86": lns,
            "TimingOriginClass": origin_cls,
            "TesterM1BarEqSignalRate": f"{n_m1_eq_sig}/{n_total}",
            "ProductionCandidateEligibility": prod_elig,
            "AuditNotes": note,
        })

    assert len(tier1_strict_pre) == 25, f"Expected 25 strict pre-OrderSend features, got {len(tier1_strict_pre)}"
    assert len(tier2_shift1_no_spread) == 90, f"Expected 90 non-spread features, got {len(tier2_shift1_no_spread)}"
    assert "spread_to_ladder_d" not in tier1_strict_pre
    assert "spread_to_ladder_d" not in tier2_shift1_no_spread
    return audit_rows, tier1_strict_pre, tier2_shift1_no_spread, all_91


class SimpleCausalRuleModel:
    """
    Transparent directional hazard baseline adapting gracefully to whichever feature subset is supplied:
      - If Tier 2/3 (full MTF): 5-factor rule from Phase 3.
      - If Tier 1 (Strict Pre-OrderSend 25): 4-factor strictly pre-OrderSend rule
        (-gann_aligned_count, -gann_above1x1_aligned_count, +atr_distance_pct, +candle_atr_norm).
    """

    def __init__(self, feat_names: List[str]):
        self.feat_names = feat_names
        full_spec = [
            ("emas_against_ratio_24", +1.0),
            ("gann_aligned_count", -1.0),
            ("M1_atr_regime", +1.0),
            ("H1_di_aligned", -1.0),
            ("H4_roc10_aligned", -1.0),
        ]
        if all(k in feat_names for k, _ in full_spec):
            self.spec = full_spec
        else:
            self.spec = [
                ("gann_aligned_count", -1.0),
                ("gann_above1x1_aligned_count", -1.0),
                ("atr_distance_pct", +1.0),
                ("candle_atr_norm", +1.0),
                ("H1_gann_dist_aligned", -1.0),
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
        p = 1.0 / (1.0 + np.exp(-z_sum / 3.0))
        return np.column_stack([1.0 - p, p])


def make_model(name: str, feat_names: List[str], pos_weight: float):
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
                class_weight="balanced_subsample", random_state=42, n_jobs=2,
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
            eval_metric="logloss", random_state=42, n_jobs=2, verbosity=0,
        )
    if name == "CatBoost":
        return CatBoostClassifier(
            iterations=200, depth=4, learning_rate=0.04, l2_leaf_reg=8.0,
            auto_class_weights="Balanced", verbose=0, random_seed=42, thread_count=2,
            allow_writing_files=False,
        )
    raise ValueError(f"Unknown model: {name}")


def fit_predict_year(m_name: str, feat_names: List[str], X_tr: np.ndarray, y_tr: np.ndarray, X_te: np.ndarray) -> np.ndarray:
    pos = max(1, int(np.sum(y_tr)))
    neg = max(1, len(y_tr) - pos)
    m = make_model(m_name, feat_names, neg / pos)
    m.fit(X_tr, y_tr)
    return m.predict_proba(X_te)[:, 1]


def matched_random_mc(
    pnls: np.ndarray,
    y_stop: np.ndarray,
    k_rem: int,
    n_mc: int = 500,
    seed: int = 42,
) -> Dict[str, object]:
    """Matched-rate random deletion Monte Carlo returning empirical Phipson-Smyth p-values (k+1)/(B+1)."""
    n = len(pnls)
    if k_rem <= 0 or k_rem >= n:
        net, _, _ = calc_pnl_stats(pnls if k_rem == 0 else np.array([]))
        st_rem = float(np.sum(y_stop) if k_rem >= n else 0.0)
        return {
            "rand_net_mean": net,
            "rand_stop_mean": st_rem,
            "mc_nets": np.full(n_mc, net),
            "mc_stops": np.full(n_mc, st_rem),
        }
    rng = np.random.default_rng(seed)
    mc_nets = np.empty(n_mc, dtype=np.float64)
    mc_stops = np.empty(n_mc, dtype=np.float64)
    all_idx = np.arange(n)
    total_pnl = float(np.sum(pnls))
    for b in range(n_mc):
        rem_idx = rng.choice(all_idx, size=k_rem, replace=False)
        mc_nets[b] = total_pnl - float(np.sum(pnls[rem_idx]))
        mc_stops[b] = float(np.sum(y_stop[rem_idx]))
    return {
        "rand_net_mean": float(np.mean(mc_nets)),
        "rand_stop_mean": float(np.mean(mc_stops)),
        "mc_nets": mc_nets,
        "mc_stops": mc_stops,
    }


def evaluate_removal_mask(
    pnls: np.ndarray,
    y_target: np.ndarray,
    y_stop: np.ndarray,
    y_acc_stop: np.ndarray,
    y_so_stop: np.ndarray,
    scores: np.ndarray,
    rem_mask: np.ndarray,
    n_mc: int = 500,
    seed: int = 42,
) -> Dict:
    n = len(pnls)
    k_rem = int(np.sum(rem_mask))
    keep = ~rem_mask
    base_net, base_pf, base_dd = calc_pnl_stats(pnls)
    net_k, pf_k, dd_k = calc_pnl_stats(pnls[keep])
    st_rem = int(np.sum(y_stop[rem_mask]))
    acc_rem = int(np.sum(y_acc_stop[rem_mask]))
    so_rem = int(np.sum(y_so_stop[rem_mask]))
    st_tot = int(np.sum(y_stop))
    t_rem = int(np.sum(y_target[rem_mask]))
    t_tot = int(np.sum(y_target))
    roc = float(roc_auc_score(y_target, scores)) if len(np.unique(y_target)) >= 2 else float("nan")
    pr = float(average_precision_score(y_target, scores)) if len(np.unique(y_target)) >= 2 else float("nan")
    mc = matched_random_mc(pnls, y_stop, k_rem, n_mc=n_mc, seed=seed)
    n_ge_net = int(np.sum(mc["mc_nets"] >= net_k))
    n_ge_stop = int(np.sum(mc["mc_stops"] >= st_rem))
    return {
        "n": n,
        "k_rem": k_rem,
        "rem_pct": 100.0 * k_rem / n if n else 0.0,
        "roc_auc": roc,
        "pr_auc": pr,
        "target_rem": t_rem,
        "target_tot": t_tot,
        "stops_rem": st_rem,
        "stops_tot": st_tot,
        "acc_stops_rem": acc_rem,
        "broker_so_rem": so_rem,
        "base_net": base_net,
        "kept_net": net_k,
        "delta_vs_base": net_k - base_net,
        "kept_pf": pf_k,
        "kept_dd": dd_k,
        "rand_net_mean": mc["rand_net_mean"],
        "vs_rand_net": net_k - mc["rand_net_mean"],
        "rand_stop_mean": mc["rand_stop_mean"],
        "p_net_emp": empirical_mc_p(n_ge_net, n_mc),
        "p_stop_emp": empirical_mc_p(n_ge_stop, n_mc),
        "mc_n_ge_net": n_ge_net,
        "mc_n_ge_stop": n_ge_stop,
        "mc_sims": n_mc,
    }


def run_p1_reproduction_4figures(setups: List[Dict], feats_91: List[str], feats_90: List[str]) -> List[Dict]:
    """
    Item 6: Exact bit-for-bit independent reproduction of the 4 reviewer HistGB B_Step5 Top20% figures:
      1. Original HistGB (91 feats, SKF(5, shuffle=True))             -> +130.76
      2. Forward Calibration (91 feats, NestedYearly 2016..y-1)       -> -55.78
      3. Without SpreadToLadderD (90 feats, SKF(5, shuffle=True))     -> -1062.68
      4. Forward Without Spread (90 feats, NestedYearly 2016..y-1)    -> -841.31
    """
    years = np.array([s["year"] for s in setups], dtype=np.int32)
    pnls = np.array([s["net_pnl"] for s in setups], dtype=np.float64)
    y_b = np.array([s["y_step5"] for s in setups], dtype=np.int32)
    y_st = np.array([s["y_stop"] for s in setups], dtype=np.int32)
    y_acc = np.array([s["y_account_stop"] for s in setups], dtype=np.int32)
    y_so = np.array([s["y_broker_stop_out"] for s in setups], dtype=np.int32)
    val_mask = np.isin(years, VAL_YEARS)

    def _run_case(case_name: str, flist: List[str], cal_mode: str, expected_val: float) -> Dict:
        X = np.array([[s["features"].get(k, np.nan) for k in flist] for s in setups], dtype=np.float64)
        # Pre-fit nested yearly models for 2016..2023 if needed
        yr_oof = {}
        if cal_mode == "NestedYearly_2016":
            for cy in range(2016, 2024):
                c_cut = datetime(cy, 1, 1)
                sub_tr = np.array([s["entry_dt"] < c_cut and s["close_dt"] < c_cut for s in setups], dtype=bool)
                sub_va = (years == cy)
                m = make_model("HistGradientBoosting", flist, 20.0)
                m.fit(X[sub_tr], y_b[sub_tr])
                yr_oof[cy] = (sub_va, m.predict_proba(X[sub_va])[:, 1])

        rem_all = np.zeros(len(setups), dtype=bool)
        sc_all = np.full(len(setups), np.nan, dtype=np.float64)
        for yt in VAL_YEARS:
            cut = datetime(yt, 1, 1)
            tr_m = np.array([s["entry_dt"] < cut and s["close_dt"] < cut for s in setups], dtype=bool)
            te_m = (years == yt)
            m_full = make_model("HistGradientBoosting", flist, 20.0)
            m_full.fit(X[tr_m], y_b[tr_m])
            p_te = m_full.predict_proba(X[te_m])[:, 1]
            sc_all[te_m] = p_te

            if cal_mode == "SKF_shuffle":
                X_tr, y_tr = X[tr_m], y_b[tr_m]
                oof = np.zeros(len(y_tr))
                skf = StratifiedKFold(n_splits=5, shuffle=True, random_state=42)
                for ti, vi in skf.split(X_tr, y_tr):
                    m = make_model("HistGradientBoosting", flist, 20.0)
                    m.fit(X_tr[ti], y_tr[ti])
                    oof[vi] = m.predict_proba(X_tr[vi])[:, 1]
                tau = float(np.quantile(oof, 0.80))
            else:
                cs = []
                for cy in range(2016, yt):
                    va_m, sc = yr_oof[cy]
                    ok = np.array([setups[i]["close_dt"] < cut for i in np.where(va_m)[0]], dtype=bool)
                    cs.append(sc[ok])
                tau = float(np.quantile(np.concatenate(cs), 0.80))
            rem_all[te_m] = p_te >= tau

        ev = evaluate_removal_mask(
            pnls[val_mask], y_b[val_mask], y_st[val_mask], y_acc[val_mask], y_so[val_mask],
            sc_all[val_mask], rem_all[val_mask], n_mc=500, seed=42,
        )
        diff = round(ev["kept_net"] - expected_val, 2)
        assert abs(diff) < 0.015, f"Reproduction mismatch for {case_name}: got {ev['kept_net']:.2f} vs {expected_val:.2f}"
        return {
            "Case": case_name,
            "FeatureCount": len(flist),
            "IncludesSpreadToLadderD": "YES" if "spread_to_ladder_d" in flist else "NO",
            "CalibrationProtocol": cal_mode,
            "SklearnVersion": sklearn.__version__,
            "EvaluationType": "ARITHMETIC_DELETION_NOT_MT5_BACKTEST",
            "ReviewerReported_NetPnL": fmt(expected_val, 2),
            "Reproduced_NetPnL": fmt(ev["kept_net"], 2),
            "ExactDiff_USD": fmt(diff, 2),
            "RemovedCount": ev["k_rem"],
            "RemovedPct": fmt(ev["rem_pct"], 2),
            "StopsRemoved_of_52": ev["stops_rem"],
            "ROC_AUC_OOS19_24": fmt(ev["roc_auc"], 4),
            "VsRandom_NetPnL": fmt(ev["vs_rand_net"], 2),
            "Empirical_P_Net_B500": fmt(ev["p_net_emp"], 4),
            "Empirical_P_Stop_B500": fmt(ev["p_stop_emp"], 4),
        }

    return [
        _run_case("1_Original_HistGB_91_SKF", feats_91, "SKF_shuffle", +130.76),
        _run_case("2_Forward_Calibration_91_NestedYearly2016", feats_91, "NestedYearly_2016", -55.78),
        _run_case("3_Without_SpreadToLadderD_90_SKF", feats_90, "SKF_shuffle", -1062.68),
        _run_case("4_Forward_Without_Spread_90_NestedYearly2016", feats_90, "NestedYearly_2016", -841.31),
    ]


def reevaluate_phase3_126_fdr(repo_root: Path) -> List[Dict]:
    """
    Item 9 (Part A): Apply Phipson-Smyth (k+1)/(B+1) + BH-FDR / Holm / Bonferroni
    to Phase 3's original 126 primary OOS_2019_2024_AGG combinations (read-only on Phase 3 CSV!).
    """
    p3_csv = repo_root / "reports" / "phase3_quant_research" / "yearly_walkforward_results.csv"
    rows = [r for r in read_csv_skip_sep(p3_csv, ",") if r["Period"] == "OOS_2019_2024_AGG"]
    assert len(rows) == 126, f"Expected 126 Phase 3 OOS_2019_2024_AGG rows, got {len(rows)}"

    # Convert raw k/500 p-values (including 0.0000!) to exact Phipson-Smyth (k+1)/501
    p_net_emp = []
    p_stop_emp = []
    for r in rows:
        k_net = int(round(float(r["Emp_pVal_NetPnL_vs_Rand"]) * 500))
        k_st = int(round(float(r["Emp_pVal_Stops_vs_Rand"]) * 500))
        p_net_emp.append(empirical_mc_p(k_net, 500))
        p_stop_emp.append(empirical_mc_p(k_st, 500))

    q_net_bh = bh_fdr(p_net_emp)
    p_net_holm = holm_bonferroni(p_net_emp)
    p_net_bonf = bonferroni(p_net_emp)
    q_st_bh = bh_fdr(p_stop_emp)
    p_st_holm = holm_bonferroni(p_stop_emp)

    out = []
    for i, r in enumerate(rows):
        out.append({
            "SourceTable": "Phase3_89d696d_Original_91Feats_SKF",
            "Target": r["Target"],
            "Model": r["Model"],
            "TrainTargetRemovePct": int(r["TrainTargetRemovePct"]),
            "RemovedPct": r["ActualRemovedPct"],
            "StopsRemoved_of_52": r["StopsRemoved"],
            "FilteredNetPnL_USD": r["ArithDel_NetPnL_USD"],
            "VsRandom_NetPnL_USD": r["ArithDel_DeltaPnL_vs_Rand_USD"],
            "Phase3_Raw_P_Net": r["Emp_pVal_NetPnL_vs_Rand"],
            "Empirical_P_Net_k1_B501": fmt(p_net_emp[i], 6),
            "BH_FDR_q_Net_126": fmt(q_net_bh[i], 6),
            "Holm_P_Net_126": fmt(p_net_holm[i], 6),
            "Bonferroni_P_Net_126": fmt(p_net_bonf[i], 6),
            "Survives_BH_FDR_05_Net": "YES" if q_net_bh[i] < 0.05 else "NO",
            "Survives_Holm_05_Net": "YES" if p_net_holm[i] < 0.05 else "NO",
            "Phase3_Raw_P_Stop": r["Emp_pVal_Stops_vs_Rand"],
            "Empirical_P_Stop_k1_B501": fmt(p_stop_emp[i], 6),
            "BH_FDR_q_Stop_126": fmt(q_st_bh[i], 6),
            "Holm_P_Stop_126": fmt(p_st_holm[i], 6),
            "Survives_BH_FDR_05_Stop": "YES" if q_st_bh[i] < 0.05 else "NO",
        })
    out.sort(key=lambda x: float(x["Empirical_P_Net_k1_B501"]))
    return out


def run_tier_full_matrix(
    tier_name: str,
    tier_label: str,
    feat_list: List[str],
    setups: List[Dict],
    run_skf_comparison: bool = True,
) -> Tuple[List[Dict], List[Dict], List[Dict]]:
    """
    Runs ALL 7 models x 3 targets across:
      - Nested Expanding Walk-Forward calibration (2016..y-1) [Adaptive Temporal Threshold]
      - Matched Removal Rate (exact OOS top-q% per year)
      - Fixed Threshold (frozen from initial 2016..2018 forward calibration)
      - Optional SKF(5, shuffle=True) internal calibration (for Item 5 head-to-head audit)
    Returns (all_126_by_regime_rows, skf_vs_nested_rows, rows_2025_split).
    """
    t0 = time.time()
    X_all = np.array([[s["features"].get(k, np.nan) for k in feat_list] for s in setups], dtype=np.float64)
    years = np.array([s["year"] for s in setups], dtype=np.int32)
    pnls = np.array([s["net_pnl"] for s in setups], dtype=np.float64)
    y_map = {
        "A_Step4Plus": np.array([s["y_step4"] for s in setups], dtype=np.int32),
        "B_Step5": np.array([s["y_step5"] for s in setups], dtype=np.int32),
        "C_Stop": np.array([s["y_stop"] for s in setups], dtype=np.int32),
    }
    y_st = y_map["C_Stop"]
    y_acc = np.array([s["y_account_stop"] for s in setups], dtype=np.int32)
    y_so = np.array([s["y_broker_stop_out"] for s in setups], dtype=np.int32)

    val_mask = np.isin(years, VAL_YEARS)
    m2025 = (years == 2025)

    # Precompute strict causal train masks for all years 2016..2025
    tr_masks: Dict[int, np.ndarray] = {}
    te_masks: Dict[int, np.ndarray] = {}
    for yr in range(2016, 2026):
        cut = datetime(yr, 1, 1)
        tr_masks[yr] = np.array([s["entry_dt"] < cut and s["close_dt"] < cut for s in setups], dtype=bool)
        te_masks[yr] = (years == yr)

    regime_rows: List[Dict] = []
    skf_vs_nested_rows: List[Dict] = []
    rows_2025: List[Dict] = []

    for t_name in TARGETS:
        y_all = y_map[t_name]
        print(f"  [{tier_name}] Target={t_name} ({len(feat_list)} feats)...")
        for m_idx, m_name in enumerate(MODEL_NAMES):
            # 1. Fit ONE forward model per year 2016..2025!
            #    2016..2024 serve BOTH as nested forward OOF calibration for later years AND as OOS test for 2019..2024!
            yr_preds: Dict[int, np.ndarray] = {}
            for yr in range(2016, 2026):
                tr_m = tr_masks[yr]
                te_m = te_masks[yr]
                yr_preds[yr] = fit_predict_year(m_name, feat_list, X_all[tr_m], y_all[tr_m], X_all[te_m])

            # Assemble OOS score vector for 2019..2025
            sc_all = np.full(len(setups), np.nan, dtype=np.float64)
            for yr in TEST_YEARS:
                sc_all[te_masks[yr]] = yr_preds[yr]

            # Build strictly causal nested calibration score pool for each test year yt in 2019..2025
            nested_cal_pool: Dict[int, np.ndarray] = {}
            for yt in TEST_YEARS:
                cut = datetime(yt, 1, 1)
                cs = []
                for cy in range(2016, yt):
                    va_idx = np.where(te_masks[cy])[0]
                    ok = np.array([setups[i]["close_dt"] < cut for i in va_idx], dtype=bool)
                    cs.append(yr_preds[cy][ok])
                nested_cal_pool[yt] = np.concatenate(cs)

            # Optional SKF(5, shuffle=True) OOF calibration for Item 5 comparison
            skf_cal_pool: Dict[int, np.ndarray] = {}
            if run_skf_comparison:
                for yt in TEST_YEARS:
                    tr_m = tr_masks[yt]
                    X_tr, y_tr = X_all[tr_m], y_all[tr_m]
                    oof = np.zeros(len(y_tr), dtype=np.float64)
                    n_sp = max(2, min(5, int(np.sum(y_tr))))
                    skf = StratifiedKFold(n_splits=n_sp, shuffle=True, random_state=42)
                    for ti, vi in skf.split(X_tr, y_tr):
                        oof[vi] = fit_predict_year(m_name, feat_list, X_tr[ti], y_tr[ti], X_tr[vi])
                    skf_cal_pool[yt] = oof

            # Evaluate ALL 6 thresholds across ALL 3 (or 4) regimes!
            for q in THRESHOLDS:
                quant = 1.0 - q / 100.0
                # Regime 1: Adaptive Temporal Threshold (Nested Expanding WF 2016..y-1)
                rem_adapt = np.zeros(len(setups), dtype=bool)
                for yt in TEST_YEARS:
                    tau = float(np.quantile(nested_cal_pool[yt], quant))
                    rem_adapt[te_masks[yt]] = yr_preds[yt] >= tau

                # Regime 2: Fixed Threshold (frozen on initial 2016..2018 forward nested pool)
                tau_fixed = float(np.quantile(nested_cal_pool[2019], quant))
                rem_fixed = np.zeros(len(setups), dtype=bool)
                for yt in TEST_YEARS:
                    rem_fixed[te_masks[yt]] = yr_preds[yt] >= tau_fixed

                # Regime 3: Matched Removal Rate (exact top-q% per OOS year -> apples-to-apples ranking test!)
                rem_matched = np.zeros(len(setups), dtype=bool)
                for yt in TEST_YEARS:
                    p_y = yr_preds[yt]
                    k_y = max(1, int(round(len(p_y) * (q / 100.0))))
                    top_idx = np.argsort(-p_y, kind="mergesort")[:k_y]
                    loc_mask = np.zeros(len(p_y), dtype=bool)
                    loc_mask[top_idx] = True
                    rem_matched[te_masks[yt]] = loc_mask

                # Regime 4 (if enabled): SKF(5, shuffle=True) internal calibration
                rem_skf = np.zeros(len(setups), dtype=bool)
                if run_skf_comparison:
                    for yt in TEST_YEARS:
                        tau_s = float(np.quantile(skf_cal_pool[yt], quant))
                        rem_skf[te_masks[yt]] = yr_preds[yt] >= tau_s

                regimes_to_eval = [
                    ("Adaptive_NestedWF_2016", rem_adapt),
                    ("Fixed_Frozen2018", rem_fixed),
                    ("Matched_RemovalRate", rem_matched),
                ]
                if run_skf_comparison:
                    regimes_to_eval.append(("SKF5_Shuffle_Internal", rem_skf))

                ev_cache = {}
                for r_name, r_mask in regimes_to_eval:
                    seed_val = 2000 + m_idx * 97 + q * 13 + len(r_name)
                    ev19 = evaluate_removal_mask(
                        pnls[val_mask], y_all[val_mask], y_st[val_mask], y_acc[val_mask], y_so[val_mask],
                        sc_all[val_mask], r_mask[val_mask], n_mc=500, seed=seed_val,
                    )
                    ev25 = evaluate_removal_mask(
                        pnls[m2025], y_all[m2025], y_st[m2025], y_acc[m2025], y_so[m2025],
                        sc_all[m2025], r_mask[m2025], n_mc=500, seed=seed_val + 777,
                    )
                    ev_cache[r_name] = (ev19, ev25)
                    regime_rows.append({
                        "Tier": tier_name,
                        "TierLabel": tier_label,
                        "FeatureCount": len(feat_list),
                        "ThresholdRegime": r_name,
                        "EvaluationType": "ARITHMETIC_DELETION_NOT_MT5_BACKTEST",
                        "Target": t_name,
                        "Model": m_name,
                        "TargetRemovePct": q,
                        "OOS19_24_RemovedCount": ev19["k_rem"],
                        "OOS19_24_RemovedPct": fmt(ev19["rem_pct"], 2),
                        "OOS19_24_ROC_AUC": fmt(ev19["roc_auc"], 4),
                        "OOS19_24_PR_AUC": fmt(ev19["pr_auc"], 4),
                        "OOS19_24_TargetRemoved": ev19["target_rem"],
                        "OOS19_24_TargetTotal": ev19["target_tot"],
                        "OOS19_24_StopsRemoved_of_52": ev19["stops_rem"],
                        "OOS19_24_NetPnL_USD": fmt(ev19["kept_net"], 2),
                        "OOS19_24_DeltaVsBase_USD": fmt(ev19["delta_vs_base"], 2),
                        "OOS19_24_PF": fmt(ev19["kept_pf"], 3),
                        "OOS19_24_MaxDD_USD": fmt(ev19["kept_dd"], 2),
                        "OOS19_24_VsRandom_USD": fmt(ev19["vs_rand_net"], 2),
                        "OOS19_24_P_Net_Emp_k1_B501": fmt(ev19["p_net_emp"], 6),
                        "OOS19_24_P_Stop_Emp_k1_B501": fmt(ev19["p_stop_emp"], 6),
                        "Y2025_RemovedPct": fmt(ev25["rem_pct"], 2),
                        "Y2025_ROC_AUC": fmt(ev25["roc_auc"], 4),
                        "Y2025_AccountStopsRemoved_of_18": ev25["acc_stops_rem"],
                        "Y2025_BrokerStopOut_5742_Removed": ev25["broker_so_rem"],
                        "Y2025_TotalStopsRemoved_of_19": ev25["stops_rem"],
                        "Y2025_NetPnL_USD": fmt(ev25["kept_net"], 2),
                        "Y2025_VsRandom_USD": fmt(ev25["vs_rand_net"], 2),
                        "Y2025_P_Net_Emp_k1_B501": fmt(ev25["p_net_emp"], 6),
                    })

                    # Item 10 standalone 2025 table (for top-20% & matched-20% and adaptive)
                    if q in (10, 15, 20, 25):
                        rows_2025.append({
                            "Tier": tier_name,
                            "ThresholdRegime": r_name,
                            "Target": t_name,
                            "Model": m_name,
                            "TargetRemovePct": q,
                            "Y2025_TotalSetups": 538,
                            "Y2025_RemovedCount": ev25["k_rem"],
                            "Y2025_RemovedPct": fmt(ev25["rem_pct"], 2),
                            "Y2025_ROC_AUC": fmt(ev25["roc_auc"], 4),
                            "Y2025_AccountStops_Total": 18,
                            "Y2025_AccountStops_Removed": ev25["acc_stops_rem"],
                            "Y2025_AccountStop_RecallPct": fmt(100.0 * ev25["acc_stops_rem"] / 18.0, 2),
                            "Y2025_BrokerStopOut_Total": 1,
                            "Y2025_BrokerStopOut_5742_Removed": ev25["broker_so_rem"],
                            "Y2025_BaseNetPnL_USD": fmt(ev25["base_net"], 2),
                            "Y2025_KeptNetPnL_USD": fmt(ev25["kept_net"], 2),
                            "Y2025_VsRandom_USD": fmt(ev25["vs_rand_net"], 2),
                            "Y2025_P_Net_Emp_k1_B501": fmt(ev25["p_net_emp"], 6),
                            "EvaluationType": "ARITHMETIC_DELETION_NOT_MT5_BACKTEST",
                        })

                if run_skf_comparison:
                    e_skf = ev_cache["SKF5_Shuffle_Internal"][0]
                    e_nst = ev_cache["Adaptive_NestedWF_2016"][0]
                    skf_vs_nested_rows.append({
                        "Tier": tier_name,
                        "Target": t_name,
                        "Model": m_name,
                        "TargetRemovePct": q,
                        "SKF_RemovedPct": fmt(e_skf["rem_pct"], 2),
                        "NestedWF_RemovedPct": fmt(e_nst["rem_pct"], 2),
                        "SKF_NetPnL_USD": fmt(e_skf["kept_net"], 2),
                        "NestedWF_NetPnL_USD": fmt(e_nst["kept_net"], 2),
                        "Delta_NestedMinusSKF_USD": fmt(e_nst["kept_net"] - e_skf["kept_net"], 2),
                        "SKF_VsRand_USD": fmt(e_skf["vs_rand_net"], 2),
                        "NestedWF_VsRand_USD": fmt(e_nst["vs_rand_net"], 2),
                        "SKF_StopsRem_of_52": e_skf["stops_rem"],
                        "NestedWF_StopsRem_of_52": e_nst["stops_rem"],
                        "SKF_P_Net_Emp": fmt(e_skf["p_net_emp"], 6),
                        "NestedWF_P_Net_Emp": fmt(e_nst["p_net_emp"], 6),
                    })

    # Apply Multiple Testing Correction (BH-FDR, Holm, Bonferroni) across each 126-row (Tier x ThresholdRegime) family!
    by_reg = {}
    for idx, row in enumerate(regime_rows):
        by_reg.setdefault(row["ThresholdRegime"], []).append(idx)
    for r_name, idxs in by_reg.items():
        assert len(idxs) == 126, f"Expected 126 combinations for {tier_name}/{r_name}, got {len(idxs)}"
        p_nets = [float(regime_rows[i]["OOS19_24_P_Net_Emp_k1_B501"]) for i in idxs]
        p_stps = [float(regime_rows[i]["OOS19_24_P_Stop_Emp_k1_B501"]) for i in idxs]
        q_net = bh_fdr(p_nets)
        h_net = holm_bonferroni(p_nets)
        b_net = bonferroni(p_nets)
        q_st = bh_fdr(p_stps)
        h_st = holm_bonferroni(p_stps)
        for j, i in enumerate(idxs):
            regime_rows[i]["OOS19_24_BH_FDR_q_Net_126"] = fmt(q_net[j], 6)
            regime_rows[i]["OOS19_24_Holm_P_Net_126"] = fmt(h_net[j], 6)
            regime_rows[i]["OOS19_24_Bonf_P_Net_126"] = fmt(b_net[j], 6)
            regime_rows[i]["OOS19_24_Survives_BH_FDR_05_Net"] = "YES" if q_net[j] < 0.05 else "NO"
            regime_rows[i]["OOS19_24_BH_FDR_q_Stop_126"] = fmt(q_st[j], 6)
            regime_rows[i]["OOS19_24_Holm_P_Stop_126"] = fmt(h_st[j], 6)
            regime_rows[i]["OOS19_24_Survives_BH_FDR_05_Stop"] = "YES" if q_st[j] < 0.05 else "NO"

    print(f"  [{tier_name}] Completed in {time.time()-t0:.1f}s ({len(regime_rows)} rows).")
    return regime_rows, skf_vs_nested_rows, rows_2025


def run_p1(file2_root: Path = FILE2_ROOT_DEFAULT, out_dir: Path = OUT_DIR_DEFAULT) -> Dict:
    t0 = time.time()
    out_dir.mkdir(parents=True, exist_ok=True)
    mq5_sha = verify_mq5_untouched(ROOT)
    setups = load_verified_5742_setups(file2_root)
    print(f"[P1] Loaded {len(setups)} verified setups (sklearn={sklearn.__version__}).")

    # Item 7: Full 91-feature MQ5 provenance audit
    audit_91, feats_tier1_25, feats_tier2_90, feats_tier3_91 = build_91_feature_origin_audit(setups)
    write_csv(out_dir / "p1_feature_origin_audit_91.csv", audit_91)
    print(f"[P1-7] Audited 91 features: Tier1_StrictPreOrder={len(feats_tier1_25)}, Tier2_Shift1NoSpread={len(feats_tier2_90)}, ExcludedFillTickSpread=1.")

    # Item 6: Exact 4-figure reviewer reproduction
    repro_4 = run_p1_reproduction_4figures(setups, feats_tier3_91, feats_tier2_90)
    write_csv(out_dir / "p1_reviewer_4figures_reproduction.csv", repro_4)
    print("[P1-6] Reproduced all 4 reviewer figures to $0.00:")
    for r in repro_4:
        print(f"    {r['Case']:46s}: rev={r['ReviewerReported_NetPnL']} vs repro={r['Reproduced_NetPnL']} (diff={r['ExactDiff_USD']}, rem={r['RemovedCount']})")

    # Item 9 (Part A): Multiple Testing Correction on Phase 3's original 126 table
    p3_fdr = reevaluate_phase3_126_fdr(ROOT)
    write_csv(out_dir / "p1_phase3_original_126_multiple_testing.csv", p3_fdr)
    n_p3_bh = sum(1 for r in p3_fdr if r["Survives_BH_FDR_05_Net"] == "YES")
    n_p3_holm = sum(1 for r in p3_fdr if r["Survives_Holm_05_Net"] == "YES")
    print(f"[P1-9A] Phase 3 original 126 combos under Phipson-Smyth (k+1)/501: BH-FDR<0.05 = {n_p3_bh}/126, Holm<0.05 = {n_p3_holm}/126.")

    # Items 5, 8, 9, 10: Full matrix on BOTH:
    #   - Tier 1: STRICT_PRE_ORDERSEND_25 (TRUE Production Candidate — 100% proven before OrderSend!)
    #   - Tier 2: SHIFT1_CLOSED_NO_SPREAD_90 (Research Candidate — excludes SpreadToLadderD; requires MQ5 capture refactor before live!)
    t1_reg, t1_skf, t1_2025 = run_tier_full_matrix(
        "Tier1_StrictPreOrder_25",
        "PRODUCTION_CANDIDATE_STRICT_PRE_ORDERSEND_25_FEATURES",
        feats_tier1_25,
        setups,
        run_skf_comparison=True,
    )
    t2_reg, t2_skf, t2_2025 = run_tier_full_matrix(
        "Tier2_Shift1NoSpread_90",
        "RESEARCH_CANDIDATE_NO_SPREAD_REQUIRES_PRE_ORDER_MQ5_CAPTURE",
        feats_tier2_90,
        setups,
        run_skf_comparison=True,
    )

    all_reg = t1_reg + t2_reg
    all_skf = t1_skf + t2_skf
    all_2025 = t1_2025 + t2_2025

    write_csv(out_dir / "p1_model_comparison_all_regimes.csv", all_reg)
    write_csv(out_dir / "p1_skf_vs_nested_wf_comparison.csv", all_skf)
    write_csv(out_dir / "p1_2025_breakdown_account_vs_broker_stopout.csv", all_2025)

    # Item 10: Explicit standalone 2025 baseline breakdown table
    s2025 = [s for s in setups if s["year"] == 2025]
    s2025_acc = [s for s in s2025 if s["stop_subtype"] == "ACCOUNT_STOP"]
    s2025_so = [s for s in s2025 if s["stop_subtype"] == "BROKER_STOP_OUT"]
    s2025_ns = [s for s in s2025 if s["y_stop"] == 0]
    assert len(s2025) == 538 and len(s2025_acc) == 18 and len(s2025_so) == 1 and len(s2025_ns) == 519

    base_2025_rows = []
    for label, sub in [
        ("2025_ALL_SETUPS", s2025),
        ("2025_ACCOUNT_STOP_ONLY", s2025_acc),
        ("2025_BROKER_STOP_OUT_5742_ONLY", s2025_so),
        ("2025_NON_STOP_ONLY", s2025_ns),
        ("2025_ALL_STOPS_COMBINED", s2025_acc + s2025_so),
    ]:
        pnls_s = np.array([s["net_pnl"] for s in sub], dtype=np.float64)
        net, pf, dd = calc_pnl_stats(pnls_s)
        ds = [s["atr_d"] for s in sub if not math.isnan(s["atr_d"])]
        base_2025_rows.append({
            "Cohort2025": label,
            "Count": len(sub),
            "SharePct": fmt(100.0 * len(sub) / len(s2025), 2),
            "Step1_3_Count": sum(1 for s in sub if s["max_step"] <= 3),
            "Step4_Count": sum(1 for s in sub if s["max_step"] == 4),
            "Step5_Count": sum(1 for s in sub if s["max_step"] == 5),
            "NetPnL_USD": fmt(net, 2),
            "AvgPnL_USD": fmt(net / len(sub), 2) if sub else "",
            "ProfitFactor": fmt(pf, 3),
            "Median_D_USD": fmt(float(np.median(ds)), 3) if ds else "",
            "Share_D_ge_4_Pct": fmt(100.0 * sum(1 for x in ds if x >= 4.0) / len(ds), 2) if ds else "",
            "MedianHoldMin": fmt(float(np.median([s["hold_min"] for s in sub])), 1) if sub else "",
        })
    write_csv(out_dir / "p1_2025_baseline_stop_subtype_split.csv", base_2025_rows)

    # Compact headline summary across Tiers & Regimes
    def summarize_family(rows_fam: List[Dict], tier_key: str, reg_key: str) -> Dict:
        sub = [r for r in rows_fam if r["Tier"] == tier_key and r["ThresholdRegime"] == reg_key]
        best_net = max(sub, key=lambda r: float(r["OOS19_24_NetPnL_USD"]))
        best_vr = max(sub, key=lambda r: float(r["OOS19_24_VsRandom_USD"]))
        best_auc = max(sub, key=lambda r: float(r["OOS19_24_ROC_AUC"]) if r["OOS19_24_ROC_AUC"] else -1)
        n_bh_net = sum(1 for r in sub if r["OOS19_24_Survives_BH_FDR_05_Net"] == "YES")
        n_bh_st = sum(1 for r in sub if r["OOS19_24_Survives_BH_FDR_05_Stop"] == "YES")
        n_pos_net = sum(1 for r in sub if float(r["OOS19_24_NetPnL_USD"]) > 0)
        return {
            "combos": len(sub),
            "positive_net_pnl_combos": n_pos_net,
            "survives_bh_fdr_05_net": n_bh_net,
            "survives_bh_fdr_05_stop": n_bh_st,
            "best_net_combo": f"{best_net['Target']}/{best_net['Model']}@{best_net['TargetRemovePct']}%",
            "best_net_usd": float(best_net["OOS19_24_NetPnL_USD"]),
            "best_net_vs_rand_usd": float(best_net["OOS19_24_VsRandom_USD"]),
            "best_net_p_emp": float(best_net["OOS19_24_P_Net_Emp_k1_B501"]),
            "best_net_q_bh": float(best_net["OOS19_24_BH_FDR_q_Net_126"]),
            "best_vs_rand_combo": f"{best_vr['Target']}/{best_vr['Model']}@{best_vr['TargetRemovePct']}%",
            "best_vs_rand_usd": float(best_vr["OOS19_24_VsRandom_USD"]),
            "best_auc_combo": f"{best_auc['Target']}/{best_auc['Model']}",
            "best_auc": float(best_auc["OOS19_24_ROC_AUC"]),
        }

    fam_summary = {}
    for tk in ("Tier1_StrictPreOrder_25", "Tier2_Shift1NoSpread_90"):
        for rk in ("Adaptive_NestedWF_2016", "Matched_RemovalRate", "Fixed_Frozen2018", "SKF5_Shuffle_Internal"):
            fam_summary[f"{tk}__{rk}"] = summarize_family(all_reg, tk, rk)

    # Check SKF vs Nested WF average inflation
    skf_diffs_t1 = [float(r["Delta_NestedMinusSKF_USD"]) for r in t1_skf]
    skf_diffs_t2 = [float(r["Delta_NestedMinusSKF_USD"]) for r in t2_skf]

    summary = {
        "mq5_sha256_4bf0b86": mq5_sha,
        "sklearn_version": sklearn.__version__,
        "p1_7_feature_audit_counts": {
            "total_phase3_features": 91,
            "AVAILABLE_BEFORE_ORDERSEND": len(feats_tier1_25),
            "AVAILABLE_ONLY_AT_FILL_total": 91 - len(feats_tier1_25),
            "AVAILABLE_ONLY_AT_FILL_live_tick_spread_excluded": 1,
            "AVAILABLE_ONLY_AT_FILL_code_shift1_mtf_refactor_required": 65,
            "AVAILABLE_AFTER_FILL": 0,
            "UNKNOWN": 0,
        },
        "p1_6_reviewer_4figures": repro_4,
        "p1_5_skf_vs_nested_wf": {
            "tier1_mean_nested_minus_skf_usd": round(float(np.mean(skf_diffs_t1)), 2),
            "tier1_median_nested_minus_skf_usd": round(float(np.median(skf_diffs_t1)), 2),
            "tier2_mean_nested_minus_skf_usd": round(float(np.mean(skf_diffs_t2)), 2),
            "tier2_median_nested_minus_skf_usd": round(float(np.median(skf_diffs_t2)), 2),
        },
        "p1_9_phase3_original_126_fdr": {
            "total_combos": 126,
            "min_empirical_p_B500": round(1.0 / 501.0, 6),
            "survives_bh_fdr_05_net": n_p3_bh,
            "survives_holm_05_net": n_p3_holm,
            "histgb_b_step5_top20_q_bh": next(
                r["BH_FDR_q_Net_126"] for r in p3_fdr
                if r["Target"] == "B_Step5" and r["Model"] == "HistGradientBoosting" and r["TrainTargetRemovePct"] == 20
            ),
        },
        "p1_8_family_summaries": fam_summary,
        "p1_10_2025_split": base_2025_rows,
        "elapsed_sec": round(time.time() - t0, 1),
    }
    write_json(out_dir / "p1_revalidation_summary.json", summary)
    print(f"[P1] Completed in {summary['elapsed_sec']}s! Family highlights:")
    for k, v in fam_summary.items():
        print(f"  {k:52s} | best_net={v['best_net_usd']:+8.2f} ({v['best_net_combo']}) | BH<0.05(Net)={v['survives_bh_fdr_05_net']:2d}/126 | best_AUC={v['best_auc']:.4f}")
    return summary


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--file2-root", type=Path, default=FILE2_ROOT_DEFAULT)
    ap.add_argument("--out-dir", type=Path, default=OUT_DIR_DEFAULT)
    args = ap.parse_args()
    run_p1(args.file2_root, args.out_dir)
