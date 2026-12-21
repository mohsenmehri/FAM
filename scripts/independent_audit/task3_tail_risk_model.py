#!/usr/bin/env python3
"""
Task 3 — Independent Zero-Leakage Pre-Order-1 Tail-Risk Modeling (Step 4+, Step 5, STOP)

Methodology:
- Feature causality strictly audited against `4bf0b86` (`t < Step1OrderSend`):
  EXCLUDES all post-fill / forming / account-state / raw-price columns
  (`FillPrice`, `CounterEMA200`, `EMA200EntryBeyondAtEntry`, `EMA200TPBeyondAtEntry`,
   `RoomAgainstATR_H1/H4`, `RoomWithATR_H1/H4`, `*_Forming`, `Balance`, `Equity`,
   Step 2..5 and outcome columns).
- Primary pre-registered feature set (`ScaleInv-74`): all 74 non-redundant, scale-invariant
  pre-Order-1 features from `Features.csv`, `DS-10`, and `DS-03` (zero feature selection on
  2014–2018 and zero tuning on 2019–2025).
- Expanding-window training starting from 2014 -> annual OOS test for Y in 2019..2025.
- Strict boundary exclusion: training window for year Y retains ONLY setups with
  `Step1FillTime < Y.01.01 00:00:00` AND `IsCensored == 0` AND `CloseTime < Y.01.01 00:00:00`.
- Per-target base learner: 50/50 ensemble of heavily regularized L2 Logistic Regression (C=0.01)
  and shallow regularized HistGradientBoostingClassifier (max_depth=2, min_samples_leaf=40, l2=15.0).
- Composite Tail-Risk Score: equal-weight empirical CDF rank average of P(Step4+), P(Step5),
  and P(STOP) strictly relative to the training-window 5-fold out-of-fold score distribution.
- High-risk (~20%) threshold: strictly the 80th percentile of training-window OOF scores.
- Incomplete year 2025* (terminated by broker Stop-Out on Setup #5742 at 2025.10.27 11:36:00)
  is reported strictly separately from complete years 2019–2024.
"""
from __future__ import annotations

import argparse
import csv
import json
import math
from collections import defaultdict
from decimal import Decimal
from pathlib import Path
from typing import Dict, List, Tuple

import numpy as np
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.impute import SimpleImputer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import average_precision_score, roc_auc_score
from sklearn.model_selection import StratifiedKFold
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler

TFS_ALL = ("M1", "M5", "M15", "M30", "H1", "H4")
TFS_FEAT = ("M1", "M5", "M15", "H1", "H4")
SCALE_MAP = {"SUPER_MINOR": 1.0, "MINOR": 2.0, "MID_MAJOR": 3.0, "MAJOR": 4.0}

CORE_DOMAIN_30 = [
    "is_buy", "atr_distance_pct", "pivot_scale_ord", "price_spread_atr14", "rsi_spread",
    "spread_to_ladder_d", "candle_atr_norm", "counter_m1_ema200_pre",
    "is_london", "is_newyork", "is_asia", "is_overlap",
    "mtf_ema200_align", "mtf_di_align", "trend_against_count", "di_against_count", "gann_aligned_count",
    "M1_atr_pct", "M1_adx", "M1_atr_regime",
    "M15_atr_pct", "M15_adx", "M15_atr_regime", "M15_bb_width_atr",
    "H1_atr_pct", "H1_di_aligned", "H1_ema200_dist_aligned",
    "H4_rsi_aligned", "H4_di_aligned", "H4_roc10_aligned",
]

EXCLUDED_LEAKAGE_COLUMNS = [
    "CounterEMA200 (4bf0b86 L16072: computed from FillPrice)",
    "EMA200EntryBeyondAtEntry (4bf0b86 L16079: computed from FillPrice)",
    "EMA200TPBeyondAtEntry (4bf0b86 L16080: computed from FillPrice/TP)",
    "RoomAgainstATR_H1/H4 & RoomWithATR_H1/H4 (4bf0b86 L16268: computed from FillPrice)",
    "FillPrice / Step1FillPrice (post-OrderSend execution price)",
    "*_Forming (shift=0 unclosed higher-TF bars)",
    "Balance / Equity / FreeMargin (path-dependent account state)",
    "Raw USD prices (SignalBarClose, M1_EMA200, ATRDistance USD in primary scale-invariant model)",
    "All Step 2..5, MAE/MFE, Duration, CloseTime, and FinalProfit outcome columns",
]


def read_csv_skip_sep(path: Path, delimiter: str = ",") -> List[Dict[str, str]]:
    with open(path, "r", encoding="utf-8-sig", newline="") as f:
        first = f.readline()
        if not first.startswith("sep="):
            f.seek(0)
        return list(csv.DictReader(f, delimiter=delimiter))


def to_float(v: str | None) -> float:
    if v is None or v == "" or v in ("NaN", "nan", "EMPTY_VALUE", "-999999", "-999999.000000", "2147483647"):
        return np.nan
    try:
        x = float(v)
        if not math.isfinite(x) or abs(x) > 1e12 or x <= -999990.0:
            return np.nan
        return x
    except ValueError:
        return np.nan


def extract_pre_order1_features(f: Dict[str, str], t: Dict[str, str], g: Dict[str, Dict[str, str]]) -> Dict[str, float]:
    """Strictly pre-Order-1 (t < Step1OrderSend) feature dictionary."""
    is_buy = 1.0 if t["Side"] == "BUY" else 0.0
    sgn = 1.0 if is_buy == 1.0 else -1.0
    sig_close = to_float(t["SignalBarClose"])
    atr_d = to_float(f["ATRDistance"])
    m1_ema200 = to_float(f["M1_EMA200"])
    span_val = to_float(t["Span"])
    entry_hr = to_float(f["EntryHour"])

    d: Dict[str, float] = {
        "is_buy": is_buy,
        "atr_distance_usd": atr_d,  # excluded from primary ScaleInv-74; retained only for USD-drift sensitivity
        "atr_distance_pct": (atr_d / sig_close) if (sig_close and sig_close > 0 and not np.isnan(atr_d)) else np.nan,
        "pivot_scale_ord": SCALE_MAP.get(t["PivotScale"], np.nan),
        "is_exact_match": 1.0 if t["TradingPatternExactMatch"] == "1" else 0.0,
        "span_log": math.log1p(max(0.0, span_val)) if not np.isnan(span_val) else np.nan,
        "gap_symmetry": to_float(t["GapSymmetry"]),
        "price_spread_atr14": to_float(t["PriceSpreadATR14"]),
        "rsi_spread": to_float(t["RSISpread"]),
        "min_prom_atr14": to_float(t["MinPromATR14"]),
        "p3_rsi_aligned": (to_float(t["P3RSI"]) - 50.0) * sgn,
        "entry_hour_sin": math.sin(2.0 * math.pi * entry_hr / 24.0) if not np.isnan(entry_hr) else np.nan,
        "entry_hour_cos": math.cos(2.0 * math.pi * entry_hr / 24.0) if not np.isnan(entry_hr) else np.nan,
        "is_london": to_float(f["IsLondon"]),
        "is_newyork": to_float(f["IsNewYork"]),
        "is_asia": to_float(f["IsAsia"]),
        "is_overlap": to_float(f["IsOverlap"]),
        "spread_to_ladder_d": to_float(f["SpreadToLadderD"]),
        "signal_clv_aligned": to_float(f["SignalCLV"]) * sgn,
        "candle_atr_norm": to_float(f["CandleATRNorm"]),
        "counter_m1_ema200_pre": (
            (1.0 if sig_close <= m1_ema200 else 0.0)
            if is_buy == 1.0
            else (1.0 if sig_close >= m1_ema200 else 0.0)
        ) if (not np.isnan(m1_ema200) and not np.isnan(sig_close)) else np.nan,
        "mtf_ema200_align": to_float(f["MTFEMA200Align"]),
        "mtf_di_align": to_float(f["MTFDIAlign"]),
        "trend_against_count": to_float(f["TrendAgainstCount"]),
        "trend_with_count": to_float(f["TrendWithCount"]),
        "di_against_count": to_float(f["DI_AgainstCount"]),
        "di_with_count": to_float(f["DI_WithCount"]),
        "gann_aligned_count": sum(
            1.0
            for tf in TFS_ALL
            if g.get(tf) and g[tf].get("Valid") == "1" and ((g[tf]["PrimaryFanBullish"] == "1") == (is_buy == 1.0))
        ),
        "h1_candle_dir_aligned": to_float(f["H1_EntryCandleDir"]) * sgn,
        "h4_candle_dir_aligned": to_float(f["H4_EntryCandleDir"]) * sgn,
    }
    for tf in TFS_FEAT:
        atr_tf = to_float(f[f"{tf}_ATR"])
        d[f"{tf}_atr_pct"] = (atr_tf / sig_close) if (sig_close and sig_close > 0 and not np.isnan(atr_tf)) else np.nan
        d[f"{tf}_adx"] = to_float(f[f"{tf}_ADX"])
        d[f"{tf}_di_aligned"] = to_float(f[f"{tf}_DI_Aligned"])
        d[f"{tf}_rsi_aligned"] = (to_float(f[f"{tf}_RSI"]) - 50.0) * sgn
        d[f"{tf}_ema200_dist_aligned"] = to_float(f[f"{tf}_EMA200DistATR"]) * sgn
        d[f"{tf}_atr_regime"] = to_float(f[f"{tf}_ATRRegime"])
        d[f"{tf}_roc10_aligned"] = to_float(f[f"{tf}_ROC10_ATR"]) * sgn
        d[f"{tf}_bb_width_atr"] = to_float(f[f"{tf}_BB_Width_ATR"])
        gr = g.get(tf)
        d[f"{tf}_gann_dist_aligned"] = (
            to_float(gr["SignedDistance1x1ATR"]) * sgn
            if (gr and gr.get("Valid") == "1")
            else np.nan
        )
    return d


def fit_predict_oof_and_test(X_tr: np.ndarray, y_tr: np.ndarray, X_te: np.ndarray) -> Tuple[np.ndarray, np.ndarray]:
    def make_lr() -> Pipeline:
        return Pipeline(
            [
                ("imp", SimpleImputer(strategy="median")),
                ("sc", StandardScaler()),
                ("lr", LogisticRegression(C=0.01, max_iter=1000)),
            ]
        )

    def make_hgb() -> HistGradientBoostingClassifier:
        return HistGradientBoostingClassifier(
            max_depth=2,
            max_iter=80,
            learning_rate=0.04,
            min_samples_leaf=40,
            l2_regularization=15.0,
            random_state=42,
        )

    skf = StratifiedKFold(n_splits=5, shuffle=False)
    oof = np.zeros(len(y_tr), dtype=np.float64)
    for i_tr, i_va in skf.split(X_tr, y_tr):
        m1, m2 = make_lr(), make_hgb()
        m1.fit(X_tr[i_tr], y_tr[i_tr])
        m2.fit(X_tr[i_tr], y_tr[i_tr])
        oof[i_va] = 0.5 * m1.predict_proba(X_tr[i_va])[:, 1] + 0.5 * m2.predict_proba(X_tr[i_va])[:, 1]

    m1_f, m2_f = make_lr(), make_hgb()
    m1_f.fit(X_tr, y_tr)
    m2_f.fit(X_tr, y_tr)
    p_te = 0.5 * m1_f.predict_proba(X_te)[:, 1] + 0.5 * m2_f.predict_proba(X_te)[:, 1]
    return oof, p_te


def cdf_rank(ref: np.ndarray, vals: np.ndarray) -> np.ndarray:
    s = np.sort(ref)
    return np.searchsorted(s, vals, side="right") / float(len(s))


def evaluate_suite(
    suite_name: str,
    fcols: List[str],
    all_feat_dicts: List[Dict[str, float]],
    labels: List[Dict[str, str]],
) -> Tuple[List[Dict], Dict[int, Dict], Dict]:
    Xm = np.array([[row[k] for k in fcols] for row in all_feat_dicts], dtype=np.float64)
    sids = [int(r["SetupID"]) for r in labels]
    ent_times = [r["Step1FillTime"] for r in labels]
    cls_times = [r["CloseTime"] for r in labels]
    is_cens = [r["IsCensored"] == "1" for r in labels]
    y_s4 = np.array([1 if int(r["MaxStep"]) >= 4 else 0 for r in labels], dtype=np.int32)
    y_s5 = np.array([1 if int(r["MaxStep"]) >= 5 else 0 for r in labels], dtype=np.int32)
    y_st = np.array([1 if r["FinalEvent"] == "STOP" else 0 for r in labels], dtype=np.int32)
    pnls_closed = [Decimal(r["FinalProfit"]).quantize(Decimal("0.01")) for r in labels]

    boundary_exclusions: Dict[int, List[int]] = {}
    yearly_rows: List[Dict] = []
    setup_oos_map: Dict[int, Dict] = {}
    per_model_preds: Dict[str, Dict[int, Tuple[List[int], np.ndarray, List[int]]]] = defaultdict(dict)

    for yr in range(2019, 2026):
        b = f"{yr}.01.01 00:00:00"
        e = f"{yr + 1}.01.01 00:00:00"

        # Strict boundary check: entered before b, NOT censored, and strictly closed before b
        entered_before = [i for i in range(len(labels)) if ent_times[i] < b]
        tr_idx = [i for i in entered_before if (not is_cens[i]) and cls_times[i] and cls_times[i] < b]
        excl_idx = [i for i in entered_before if i not in set(tr_idx)]
        boundary_exclusions[yr] = [sids[i] for i in excl_idx]

        te_idx = [i for i in range(len(labels)) if b <= ent_times[i] < e]

        oof4, te4 = fit_predict_oof_and_test(Xm[tr_idx], y_s4[tr_idx], Xm[te_idx])
        oof5, te5 = fit_predict_oof_and_test(Xm[tr_idx], y_s5[tr_idx], Xm[te_idx])
        oofS, teS = fit_predict_oof_and_test(Xm[tr_idx], y_st[tr_idx], Xm[te_idx])

        oof_c = (cdf_rank(oof4, oof4) + cdf_rank(oof5, oof5) + cdf_rank(oofS, oofS)) / 3.0
        te_c = (cdf_rank(oof4, te4) + cdf_rank(oof5, te5) + cdf_rank(oofS, teS)) / 3.0

        thrs = {
            "Composite": float(np.quantile(oof_c, 0.80)),
            "Step4+": float(np.quantile(oof4, 0.80)),
            "Step5": float(np.quantile(oof5, 0.80)),
            "STOP": float(np.quantile(oofS, 0.80)),
        }
        te_scores = {"Composite": te_c, "Step4+": te4, "Step5": te5, "STOP": teS}

        for pos, i in enumerate(te_idx):
            sid = sids[i]
            setup_oos_map[sid] = {
                "TestYear": yr,
                "TrainWindowEnd": f"{yr - 1}.12.31 23:59:59",
                "TrainCount": len(tr_idx),
                "RiskScore_Composite": f"{te_c[pos]:.6f}",
                "TrainThreshold_Composite_Q80": f"{thrs['Composite']:.6f}",
                "Flag_Top20_Composite": 1 if te_c[pos] >= thrs["Composite"] else 0,
                "Prob_Step4Plus": f"{te4[pos]:.6f}",
                "TrainThreshold_Step4Plus_Q80": f"{thrs['Step4+']:.6f}",
                "Flag_Top20_Step4Plus": 1 if te4[pos] >= thrs["Step4+"] else 0,
                "Prob_Step5": f"{te5[pos]:.6f}",
                "TrainThreshold_Step5_Q80": f"{thrs['Step5']:.6f}",
                "Flag_Top20_Step5": 1 if te5[pos] >= thrs["Step5"] else 0,
                "Prob_STOP": f"{teS[pos]:.6f}",
                "TrainThreshold_STOP_Q80": f"{thrs['STOP']:.6f}",
                "Flag_Top20_STOP": 1 if teS[pos] >= thrs["STOP"] else 0,
            }

        for mkey in ("Composite", "Step4+", "Step5", "STOP"):
            sc = te_scores[mkey]
            thr = thrs[mkey]
            flags = [1 if float(x) >= thr else 0 for x in sc]
            per_model_preds[mkey][yr] = (te_idx, sc, flags)

            n_tot = len(te_idx)
            n_rm = sum(flags)
            base_pnl = sum(pnls_closed[i] for i in te_idx)
            lost_profit = sum(pnls_closed[i] for i, fl in zip(te_idx, flags) if fl and pnls_closed[i] > 0)
            avoided_loss = sum(-pnls_closed[i] for i, fl in zip(te_idx, flags) if fl and pnls_closed[i] < 0)
            net_delta = avoided_loss - lost_profit
            kept_pnl = base_pnl + net_delta
            rand_null = (-base_pnl * Decimal(n_rm) / Decimal(n_tot)).quantize(Decimal("0.01"))
            skill_alpha = (net_delta - rand_null).quantize(Decimal("0.01"))

            fl_5742 = [fl for i, fl in zip(te_idx, flags) if sids[i] == 5742]
            yearly_rows.append(
                {
                    "Suite": suite_name,
                    "Model": mkey,
                    "Period": "2025_INCOMPLETE" if yr == 2025 else str(yr),
                    "IsIncompleteYear": 1 if yr == 2025 else 0,
                    "TrainCount": len(tr_idx),
                    "BoundaryExcludedCount": len(excl_idx),
                    "BoundaryExcludedSetupIDs": ";".join(str(x) for x in boundary_exclusions[yr]),
                    "TrainThreshold_Q80": f"{thr:.6f}",
                    "TotalSetups": n_tot,
                    "RemovedCount": n_rm,
                    "RemovedPct": f"{100.0 * n_rm / n_tot:.2f}",
                    "StopsAvoided": sum(int(y_st[i]) for i, fl in zip(te_idx, flags) if fl),
                    "StopsTotal": sum(int(y_st[i]) for i in te_idx),
                    "Step5Captured": sum(int(y_s5[i]) for i, fl in zip(te_idx, flags) if fl),
                    "Step5Total": sum(int(y_s5[i]) for i in te_idx),
                    "Step4Captured": sum(int(y_s4[i]) for i, fl in zip(te_idx, flags) if fl),
                    "Step4Total": sum(int(y_s4[i]) for i in te_idx),
                    "AUC_Step4": f"{roc_auc_score(y_s4[te_idx], sc):.4f}",
                    "AUC_Step5": f"{roc_auc_score(y_s5[te_idx], sc):.4f}",
                    "AUC_STOP": f"{roc_auc_score(y_st[te_idx], sc):.4f}",
                    "BaselineClosedPnL_USD": f"{base_pnl:.2f}",
                    "LostProfit_USD": f"{lost_profit:.2f}",
                    "AvoidedLoss_USD": f"{avoided_loss:.2f}",
                    "NetPnLImpact_USD": f"{net_delta:.2f}",
                    "KeptClosedPnL_USD": f"{kept_pnl:.2f}",
                    "RandomRemovalNull_USD": f"{rand_null:.2f}",
                    "SkillAlpha_USD": f"{skill_alpha:.2f}",
                    "PermutationPValue_10k": "",
                    "StopOut5742Flagged": str(fl_5742[0]) if fl_5742 else "",
                }
            )

    # Compute 2019-2024 COMPLETE YEARS aggregate rows + 10,000-draw stratified permutation p-value
    agg_summary: Dict[str, Dict] = {}
    for mkey in ("Composite", "Step4+", "Step5", "STOP"):
        rows_19_24 = [r for r in yearly_rows if r["Model"] == mkey and r["IsIncompleteYear"] == 0]
        idx_19_24 = [i for yr in range(2019, 2025) for i in per_model_preds[mkey][yr][0]]
        sc_19_24 = np.concatenate([per_model_preds[mkey][yr][1] for yr in range(2019, 2025)])

        tot_n = sum(r["TotalSetups"] for r in rows_19_24)
        tot_rm = sum(r["RemovedCount"] for r in rows_19_24)
        tot_base = sum(Decimal(r["BaselineClosedPnL_USD"]) for r in rows_19_24)
        tot_lp = sum(Decimal(r["LostProfit_USD"]) for r in rows_19_24)
        tot_al = sum(Decimal(r["AvoidedLoss_USD"]) for r in rows_19_24)
        tot_nd = tot_al - tot_lp
        tot_kept = tot_base + tot_nd
        tot_null = (-tot_base * Decimal(tot_rm) / Decimal(tot_n)).quantize(Decimal("0.01"))
        tot_alpha = (tot_nd - tot_null).quantize(Decimal("0.01"))

        # Exact year-matched permutation test (10,000 draws)
        rng = np.random.default_rng(42)
        null_draws = np.zeros(10000, dtype=np.float64)
        for yr in range(2019, 2025):
            te_i, _, fls = per_model_preds[mkey][yr]
            k = sum(fls)
            p_arr = np.array([float(-pnls_closed[i]) for i in te_i], dtype=np.float64)
            n_yr = len(p_arr)
            for d in range(10000):
                null_draws[d] += p_arr[rng.choice(n_yr, size=k, replace=False)].sum()
        pval_19_24 = float((null_draws >= float(tot_nd)).mean())

        agg_row = {
            "Suite": suite_name,
            "Model": mkey,
            "Period": "2019-2024_COMPLETE",
            "IsIncompleteYear": 0,
            "TrainCount": "",
            "BoundaryExcludedCount": sum(r["BoundaryExcludedCount"] for r in rows_19_24),
            "BoundaryExcludedSetupIDs": "2390;2874;3406;4588",
            "TrainThreshold_Q80": "YEARLY_TRAIN_Q80",
            "TotalSetups": tot_n,
            "RemovedCount": tot_rm,
            "RemovedPct": f"{100.0 * tot_rm / tot_n:.2f}",
            "StopsAvoided": sum(r["StopsAvoided"] for r in rows_19_24),
            "StopsTotal": sum(r["StopsTotal"] for r in rows_19_24),
            "Step5Captured": sum(r["Step5Captured"] for r in rows_19_24),
            "Step5Total": sum(r["Step5Total"] for r in rows_19_24),
            "Step4Captured": sum(r["Step4Captured"] for r in rows_19_24),
            "Step4Total": sum(r["Step4Total"] for r in rows_19_24),
            "AUC_Step4": f"{roc_auc_score(y_s4[idx_19_24], sc_19_24):.4f}",
            "AUC_Step5": f"{roc_auc_score(y_s5[idx_19_24], sc_19_24):.4f}",
            "AUC_STOP": f"{roc_auc_score(y_st[idx_19_24], sc_19_24):.4f}",
            "BaselineClosedPnL_USD": f"{tot_base:.2f}",
            "LostProfit_USD": f"{tot_lp:.2f}",
            "AvoidedLoss_USD": f"{tot_al:.2f}",
            "NetPnLImpact_USD": f"{tot_nd:.2f}",
            "KeptClosedPnL_USD": f"{tot_kept:.2f}",
            "RandomRemovalNull_USD": f"{tot_null:.2f}",
            "SkillAlpha_USD": f"{tot_alpha:.2f}",
            "PermutationPValue_10k": f"{pval_19_24:.4f}",
            "StopOut5742Flagged": "",
        }
        yearly_rows.append(agg_row)
        r25 = next(r for r in yearly_rows if r["Model"] == mkey and r["IsIncompleteYear"] == 1)
        agg_summary[mkey] = {"complete_2019_2024": agg_row, "incomplete_2025": r25}

    return yearly_rows, setup_oos_map, {"boundary_exclusions": boundary_exclusions, "models": agg_summary}


def run_task3(file2_root: Path, out_dir: Path) -> Dict:
    out_dir.mkdir(parents=True, exist_ok=True)
    run_dir = (
        file2_root
        / "Files"
        / "FAM_Runs"
        / "20140103_000000_T421755000_U889_A42298BB9_XAUUSD_PERIOD_M1"
    )

    labels = read_csv_skip_sep(
        run_dir / "RX_XAUUSD_RX_20140103_000000_T421755000_U889_A42298BB9_XAUUSD_PERIOD_M1_Labels.csv"
    )
    feats = {
        int(r["SetupID"]): r
        for r in read_csv_skip_sep(
            run_dir / "RX_XAUUSD_RX_20140103_000000_T421755000_U889_A42298BB9_XAUUSD_PERIOD_M1_Features.csv"
        )
    }
    tds = {
        int(r["SetupID"]): r
        for r in read_csv_skip_sep(
            run_dir / "FAM_MT5Research_TESTER_123456_XAUUSD_20140103_000000_T421755000_U889_A42298BB9_XAUUSD_PERIOD_M1_TradingDivergenceSignals.csv",
            delimiter=";",
        )
        if r["WasExecuted"] == "1"
    }
    gann_raw = read_csv_skip_sep(
        run_dir / "FAM_MT5Research_TESTER_123456_XAUUSD_20140103_000000_T421755000_U889_A42298BB9_XAUUSD_PERIOD_M1_GannSignal.csv",
        delimiter=";",
    )
    gann: Dict[int, Dict[str, Dict[str, str]]] = defaultdict(dict)
    for r in gann_raw:
        if r["SetupID"]:
            gann[int(r["SetupID"])][r["Timeframe"]] = r

    assert len(labels) == 5742
    assert len(feats) == 5742
    assert len(tds) == 5742

    all_feat_dicts = [
        extract_pre_order1_features(feats[int(r["SetupID"])], tds[int(r["SetupID"])], gann[int(r["SetupID"])])
        for r in labels
    ]
    scale_inv_74 = [k for k in all_feat_dicts[0].keys() if k != "atr_distance_usd"]
    assert len(scale_inv_74) == 74

    # Primary pre-registered zero-selection suite: ScaleInv-74
    primary_yearly, primary_oos_map, primary_meta = evaluate_suite(
        "ScaleInv-74", scale_inv_74, all_feat_dicts, labels
    )
    # Sensitivity suites (documented transparently in summary JSON & report)
    core30_yearly, _, core30_meta = evaluate_suite(
        "CoreDomain-30", CORE_DOMAIN_30, all_feat_dicts, labels
    )
    core31_yearly, _, core31_meta = evaluate_suite(
        "CoreDomain-30+USD", CORE_DOMAIN_30 + ["atr_distance_usd"], all_feat_dicts, labels
    )

    # Write SetupID Risk Score CSV (ALL 5,742 setups: 2014–2018 TRAIN_ONLY with blank OOS score; 2019–2025 OOS)
    setup_csv_rows = []
    for r in labels:
        sid = int(r["SetupID"])
        yr = int(r["Step1FillTime"][:4])
        oos = primary_oos_map.get(sid)
        is_oos = oos is not None
        setup_csv_rows.append(
            {
                "SetupID": sid,
                "EntryYear": yr,
                "SplitRole": "OOS_2025_INCOMPLETE" if yr == 2025 else ("OOS_COMPLETE" if is_oos else "TRAIN_ONLY"),
                "Direction": feats[sid]["Direction"].upper(),
                "Step1FillTime": r["Step1FillTime"],
                "CloseTime": r["CloseTime"],
                "IsCensored": int(r["IsCensored"]),
                "MaxStep": int(r["MaxStep"]),
                "FinalEvent": r["FinalEvent"],
                "FinalProfit_Labels_USD": f"{Decimal(r['FinalProfit']):.2f}",
                "MT5RealizedIncludingStopOut_USD": "-242.57" if sid == 5742 else f"{Decimal(r['FinalProfit']):.2f}",
                "ATRDistance_USD": f"{Decimal(feats[sid]['ATRDistance']):.3f}",
                "TrainCount": oos["TrainCount"] if is_oos else "",
                "RiskScore_Composite": oos["RiskScore_Composite"] if is_oos else "",
                "TrainThreshold_Composite_Q80": oos["TrainThreshold_Composite_Q80"] if is_oos else "",
                "Flag_Top20_Composite": oos["Flag_Top20_Composite"] if is_oos else "",
                "Prob_Step4Plus": oos["Prob_Step4Plus"] if is_oos else "",
                "TrainThreshold_Step4Plus_Q80": oos["TrainThreshold_Step4Plus_Q80"] if is_oos else "",
                "Flag_Top20_Step4Plus": oos["Flag_Top20_Step4Plus"] if is_oos else "",
                "Prob_Step5": oos["Prob_Step5"] if is_oos else "",
                "TrainThreshold_Step5_Q80": oos["TrainThreshold_Step5_Q80"] if is_oos else "",
                "Flag_Top20_Step5": oos["Flag_Top20_Step5"] if is_oos else "",
                "Prob_STOP": oos["Prob_STOP"] if is_oos else "",
                "TrainThreshold_STOP_Q80": oos["TrainThreshold_STOP_Q80"] if is_oos else "",
                "Flag_Top20_STOP": oos["Flag_Top20_STOP"] if is_oos else "",
            }
        )

    def write_csv(path: Path, rows: List[Dict]) -> None:
        with open(path, "w", encoding="utf-8", newline="") as f:
            w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
            w.writeheader()
            w.writerows(rows)

    write_csv(out_dir / "task3_setup_risk_scores.csv", setup_csv_rows)
    write_csv(out_dir / "task3_yearly_oos_impact.csv", primary_yearly)
    write_csv(
        out_dir / "task3_sensitivity_yearly_oos_impact.csv",
        core30_yearly + core31_yearly,
    )

    # 2025 Structural Break diagnostic: yearly STOP MaxStep & ATRDistance median
    stop_regime_by_year = {}
    for yr in range(2014, 2026):
        yr_rows = [r for r in labels if r["Step1FillTime"].startswith(f"{yr}.")]
        st_rows = [r for r in yr_rows if r["FinalEvent"] == "STOP"]
        all_d = [float(feats[int(r["SetupID"])]["ATRDistance"]) for r in yr_rows]
        st_d = [float(feats[int(r["SetupID"])]["ATRDistance"]) for r in st_rows]
        stop_regime_by_year[str(yr)] = {
            "total_setups": len(yr_rows),
            "stops": len(st_rows),
            "stops_step3": sum(1 for r in st_rows if int(r["MaxStep"]) == 3),
            "stops_step4": sum(1 for r in st_rows if int(r["MaxStep"]) == 4),
            "stops_step5": sum(1 for r in st_rows if int(r["MaxStep"]) == 5),
            "median_atr_distance_all_usd": f"{float(np.median(all_d)):.3f}",
            "median_atr_distance_stop_usd": f"{float(np.median(st_d)):.3f}" if st_d else "",
        }

    summary = {
        "primary_suite": "ScaleInv-74",
        "primary_feature_count": len(scale_inv_74),
        "primary_features": scale_inv_74,
        "excluded_leakage_columns": EXCLUDED_LEAKAGE_COLUMNS,
        "total_setups_in_csv": len(setup_csv_rows),
        "train_only_setups_2014_2018": sum(1 for r in setup_csv_rows if r["SplitRole"] == "TRAIN_ONLY"),
        "oos_complete_setups_2019_2024": sum(1 for r in setup_csv_rows if r["SplitRole"] == "OOS_COMPLETE"),
        "oos_incomplete_setups_2025": sum(1 for r in setup_csv_rows if r["SplitRole"] == "OOS_2025_INCOMPLETE"),
        "boundary_exclusions_by_test_year": primary_meta["boundary_exclusions"],
        "primary_results": primary_meta["models"],
        "sensitivity_core30_results": core30_meta["models"],
        "sensitivity_core30_plus_usd_results": core31_meta["models"],
        "stop_regime_by_year_2014_2025": stop_regime_by_year,
    }
    with open(out_dir / "task3_model_summary.json", "w", encoding="utf-8") as jf:
        json.dump(summary, jf, indent=2)
    return summary


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--file2-root", type=Path, default=Path("/tmp/fam_file2"))
    ap.add_argument("--out-dir", type=Path, default=Path("reports/independent_audit_316d0ac"))
    args = ap.parse_args()
    s = run_task3(args.file2_root, args.out_dir)
    print(
        json.dumps(
            {
                "primary_suite": s["primary_suite"],
                "feature_count": s["primary_feature_count"],
                "boundary_exclusions": s["boundary_exclusions_by_test_year"],
                "primary_composite_2019_2024": s["primary_results"]["Composite"]["complete_2019_2024"],
                "primary_composite_2025": s["primary_results"]["Composite"]["incomplete_2025"],
            },
            indent=2,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
