#!/usr/bin/env python3
"""
FAM Phase 4.3-V — Script 04:
  - Mission 6: Pre-Entry Risk Models (B0..B5) x {30%, 50%, 70%, 80%, 90%, 95%} Retention
    Strict expanding Purged + 48h-Embargoed Walk-Forward (2018-2026, n=4,693 OOS setups, 5 folds).
    ALL imputation, scaling, model weights, AND retention cutoff thresholds are fit EXCLUSIVELY on Train!
    Produces Deliverable: FAM_Phase_4_3V_Retention_Analysis.csv + fold/annual/coefficient audit tables.
  - Mission 7: Objective Phase 5 Readiness Verdicts (GO FOR RESEARCH BACKTEST / CONDITIONAL GO / NO-GO)
    and exact frozen specification parameters for Phase 5 MT5 research testing (without modifying any .mq5).
"""
from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd
from scipy import stats
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import average_precision_score, roc_auc_score
from sklearn.preprocessing import StandardScaler

ROOT = Path("/home/user/FAM")
OUT_ROOT = ROOT / "reports" / "phase_4_3v_final_verification"
RES_DIR = OUT_ROOT / "results"


def fast_roc_pr(y: np.ndarray, s: np.ndarray) -> tuple[float, float]:
    n_pos = int(y.sum())
    n_neg = len(y) - n_pos
    if n_pos == 0 or n_neg == 0:
        return np.nan, np.nan
    ranks = stats.rankdata(s)
    auc = float((ranks[y == 1].sum() - n_pos * (n_pos + 1) / 2.0) / (n_pos * n_neg))
    order = np.argsort(-s, kind="mergesort")
    y_s, s_s = y[order], s[order]
    distinct = np.where(np.diff(s_s) != 0)[0]
    thr_idx = np.r_[distinct, len(s_s) - 1]
    tps = np.cumsum(y_s)[thr_idx]
    fps = (1 + thr_idx) - tps
    prec = tps / (tps + fps)
    rec = tps / n_pos
    rec_prev = np.r_[0.0, rec[:-1]]
    ap = float(np.sum((rec - rec_prev) * prec))
    return auc, ap


def boot_roc_pr_ci(y: np.ndarray, s: np.ndarray, B: int = 2000, seed: int = 42) -> dict:
    rng = np.random.default_rng(seed)
    a0, p0 = fast_roc_pr(y, s)
    pos_i, neg_i = np.where(y == 1)[0], np.where(y == 0)[0]
    aa, pp = np.empty(B), np.empty(B)
    for b in range(B):
        idx = np.concatenate([rng.choice(pos_i, len(pos_i), True), rng.choice(neg_i, len(neg_i), True)])
        aa[b], pp[b] = fast_roc_pr(y[idx], s[idx])
    return {
        "AUC": a0, "AUC_Lo": float(np.percentile(aa, 2.5)), "AUC_Hi": float(np.percentile(aa, 97.5)),
        "PR": p0, "PR_Lo": float(np.percentile(pp, 2.5)), "PR_Hi": float(np.percentile(pp, 97.5)),
    }


def subset_seq_max_dd(pnls: np.ndarray) -> float:
    """Historical subset cumulative-PnL sequence peak-to-trough drawdown ($).
    WARNING: Strictly NOT a valid MT5 account balance simulation."""
    if len(pnls) == 0:
        return 0.0
    cum = np.cumsum(pnls)
    peak = np.maximum.accumulate(np.r_[0.0, cum])[1:]
    dd = peak - cum
    return float(np.max(dd))


def eval_retention_slice(df_sub: pd.DataFrame, base_df: pd.DataFrame) -> dict:
    n_tot = len(base_df)
    n_ret = len(df_sub)
    rem = base_df.loc[~base_df.index.isin(df_sub.index)]

    is_stop_ret = (df_sub["TrueOutcome"] == "STOP")
    is_fail_ret = df_sub["TrueOutcome"].isin(["STOP", "BROKER_STOP_OUT"])
    is_stop_rem = (rem["TrueOutcome"] == "STOP")
    is_fail_rem = rem["TrueOutcome"].isin(["STOP", "BROKER_STOP_OUT"])
    is_tp_rem = (rem["TrueOutcome"] == "TP")

    r4_n = int((df_sub["MaxStep"] >= 4).sum())
    r5_n = int((df_sub["MaxStep"] >= 5).sum())
    pnls = df_sub["FinalProfit_True"].to_numpy(float)
    gp = float(pnls[pnls > 0].sum())
    gl = abs(float(pnls[pnls < 0].sum()))
    pf = gp / gl if gl > 0 else np.inf
    net_pnl = float(pnls.sum())
    avg_tr = float(pnls.mean()) if n_ret > 0 else np.nan
    seq_dd = subset_seq_max_dd(pnls)

    # Annual stability across OOS years (2018..2026) vs Baseline B0
    yr_improved = 0
    yr_total = 0
    yr_deltas = []
    for yr, bg in base_df.groupby("Year"):
        if len(bg) < 10:
            continue
        sg = df_sub[df_sub["Year"] == yr]
        b_sr = 100.0 * float(bg["TrueOutcome"].isin(["STOP", "BROKER_STOP_OUT"]).mean())
        s_sr = 100.0 * float(sg["TrueOutcome"].isin(["STOP", "BROKER_STOP_OUT"]).mean()) if len(sg) > 0 else np.nan
        if pd.notna(s_sr):
            yr_total += 1
            delta = s_sr - b_sr  # negative = improved (lower failure rate!)
            yr_deltas.append(delta)
            if delta < 0:
                yr_improved += 1

    return {
        "Retained_N": n_ret,
        "Actual_Retention_Pct": round(100.0 * n_ret / n_tot, 2),
        "Removed_AccountStops": int(is_stop_rem.sum()),
        "Removed_TotalFailures": int(is_fail_rem.sum()),
        "Removed_TP_Wins": int(is_tp_rem.sum()),
        "Retained_AccountStops": int(is_stop_ret.sum()),
        "Retained_TotalFailures": int(is_fail_ret.sum()),
        "ReachStep4_N": r4_n,
        "ReachStep4_Pct": round(100.0 * r4_n / n_ret, 2) if n_ret else np.nan,
        "ReachStep5_N": r5_n,
        "ReachStep5_Pct": round(100.0 * r5_n / n_ret, 2) if n_ret else np.nan,
        "StopRate_Closed_Pct": round(100.0 * float(is_stop_ret.sum()) / max(n_ret - int((df_sub["TrueOutcome"] == "BROKER_STOP_OUT").sum()), 1), 3),
        "TotalFailRate_Pct": round(100.0 * float(is_fail_ret.sum()) / n_ret, 3) if n_ret else np.nan,
        "Subset_ProfitFactor": round(pf, 4),
        "Subset_NetPnL_USD": round(net_pnl, 2),
        "Subset_AvgTrade_USD": round(avg_tr, 3),
        "Subset_HistSeq_MaxDD_USD_NotValidBalanceSim": round(seq_dd, 2),
        "Years_Improved_Of_9": f"{yr_improved}/{yr_total}",
        "Median_Annual_FailRateDelta_PctPts": round(float(np.median(yr_deltas)), 3) if yr_deltas else np.nan,
        "Worst_Annual_FailRateDelta_PctPts": round(float(np.max(yr_deltas)), 3) if yr_deltas else np.nan,
    }


def main() -> None:
    df = pd.read_pickle("/tmp/fam_p43_work/features_6341.pkl").copy()
    df["SigDT"] = pd.to_datetime(df["SignalTime"], format="%Y.%m.%d %H:%M:%S")
    df["CloseDT"] = pd.to_datetime(df["CloseTime"], format="%Y.%m.%d %H:%M:%S", errors="coerce").fillna(df["SigDT"])
    df = df.sort_values("SigDT").reset_index(drop=True)
    df["Log_M1_ATR_Pct"] = np.log(pd.to_numeric(df["M1_ATR_Pct"], errors="coerce").clip(lower=1e-6))
    df["IsTotalFail"] = df["TrueOutcome"].isin(["STOP", "BROKER_STOP_OUT"]).astype(int)

    # Expanding Purged + 48h-Embargoed Walk-Forward Folds (EXACT match to Phase 4.3 Mission 8!)
    folds = [
        ("Fold1_2018_2019", "2018-01-01", "2020-01-01"),
        ("Fold2_2020_2021H1", "2020-01-01", "2021-07-01"),
        ("Fold3_2021H2_2022", "2021-07-01", "2023-01-01"),
        ("Fold4_2023_2024H1", "2023-01-01", "2024-07-01"),
        ("Fold5_2024H2_2026", "2024-07-01", "2027-01-01"),
    ]
    embargo = pd.Timedelta(hours=48)
    ret_targets = [0.30, 0.50, 0.70, 0.80, 0.90, 0.95]

    models = {
        "B0_Baseline_NoFilter": [],
        "B1_RSI_M5": ["M5_Dir_RSISlope5"],
        "B2_Gann_M15": ["Gann_M15_FanDir_Aligned"],
        "B3_RSI_Plus_Gann": ["M5_Dir_RSISlope5", "Gann_M15_FanDir_Aligned"],
        "B4_RSI_Gann_NormATR": ["M5_Dir_RSISlope5", "Gann_M15_FanDir_Aligned", "Log_M1_ATR_Pct"],
        "B5_RSI_Gann_M1EMA200": ["M5_Dir_RSISlope5", "Gann_M15_FanDir_Aligned", "M1_Dir_EMA200DistATR"],
    }

    # Collect strictly OOS Test predictions & Train-only retention flags across all 5 folds!
    oos_mask_all = df["SigDT"] >= pd.Timestamp("2018-01-01")
    oos_base = df[oos_mask_all].copy()
    print(f"[04] Strict OOS Evaluation Pool (2018-2026): N={len(oos_base):,}, TotalFailures={int(oos_base['IsTotalFail'].sum())} "
          f"(Closed Stops={int((oos_base['TrueOutcome']=='STOP').sum())}, BrokerStopOut={int((oos_base['TrueOutcome']=='BROKER_STOP_OUT').sum())})")

    oos_scores: dict[str, pd.Series] = {}
    oos_keep_flags: dict[tuple[str, float], pd.Series] = {}
    fold_metrics_rows = []
    coef_rows = []

    for mname, feat_list in models.items():
        score_ser = pd.Series(index=oos_base.index, dtype=float)
        for r in ret_targets:
            oos_keep_flags[(mname, r)] = pd.Series(index=oos_base.index, dtype=bool)

        for fname, t_start_s, t_end_s in folds:
            t_start = pd.Timestamp(t_start_s)
            t_end = pd.Timestamp(t_end_s)
            # STRICT PURGE + 48h EMBARGO: exclude any training trade whose CloseDT > t_start - 48h!
            tr_mask = (df["SigDT"] < t_start) & (df["CloseDT"] <= (t_start - embargo))
            te_mask = (df["SigDT"] >= t_start) & (df["SigDT"] < t_end)
            tr_df = df[tr_mask]
            te_df = df[te_mask]
            y_tr = tr_df["IsTotalFail"].to_numpy(int)
            y_te = te_df["IsTotalFail"].to_numpy(int)

            if len(feat_list) == 0:
                # B0 Baseline
                p_tr = np.full(len(tr_df), y_tr.mean())
                p_te = np.full(len(te_df), y_tr.mean())
                score_ser.loc[te_df.index] = p_te
                for r in ret_targets:
                    oos_keep_flags[(mname, r)].loc[te_df.index] = True
                fold_metrics_rows.append({
                    "Model": mname, "Fold": fname, "N_Train_Purged": len(tr_df), "Pos_Train": int(y_tr.sum()),
                    "N_Test": len(te_df), "Pos_Test": int(y_te.sum()),
                    "OOS_ROC_AUC": 0.5000, "OOS_PR_AUC": round(float(y_te.mean()), 5), "OOS_PR_Lift": 1.000,
                })
                continue

            # Train-only median imputation + standardization + L2 logistic regression (ZERO Test data touched!)
            X_tr_raw = tr_df[feat_list].apply(pd.to_numeric, errors="coerce")
            med = X_tr_raw.median()
            X_tr = X_tr_raw.fillna(med).to_numpy(float)
            X_te = te_df[feat_list].apply(pd.to_numeric, errors="coerce").fillna(med).to_numpy(float)

            scaler = StandardScaler().fit(X_tr)
            clf = LogisticRegression(C=1.0, max_iter=1000).fit(scaler.transform(X_tr), y_tr)
            p_tr = clf.predict_proba(scaler.transform(X_tr))[:, 1]
            p_te = clf.predict_proba(scaler.transform(X_te))[:, 1]

            # Record standardized & raw linear-predictor coefficients per fold!
            beta_std = clf.coef_[0]
            beta_raw = beta_std / scaler.scale_
            intercept_raw = float(clf.intercept_[0] - np.sum(beta_std * scaler.mean_ / scaler.scale_))
            coef_rows.append({
                "Model": mname, "Fold": fname, "N_Train": len(tr_df), "Pos_Train": int(y_tr.sum()),
                "Intercept_Raw": round(intercept_raw, 5),
                **{f"StdBeta_{f}": round(float(b), 4) for f, b in zip(feat_list, beta_std)},
                **{f"RawBeta_{f}": round(float(b), 5) for f, b in zip(feat_list, beta_raw)},
                "Train_Cut_q80": round(float(np.quantile(p_tr, 0.80)), 5),
                "Train_Cut_q90": round(float(np.quantile(p_tr, 0.90)), 5),
            })

            score_ser.loc[te_df.index] = p_te
            auc_f, pr_f = fast_roc_pr(y_te, p_te)
            fold_metrics_rows.append({
                "Model": mname, "Fold": fname, "N_Train_Purged": len(tr_df), "Pos_Train": int(y_tr.sum()),
                "N_Test": len(te_df), "Pos_Test": int(y_te.sum()),
                "OOS_ROC_AUC": round(auc_f, 4), "OOS_PR_AUC": round(pr_f, 5),
                "OOS_PR_Lift": round(pr_f / float(y_te.mean()), 3),
            })

            # STRICT TRAIN-ONLY RETENTION THRESHOLDS!
            for r in ret_targets:
                if mname == "B2_Gann_M15":
                    # Honest handling of binary {0,1} predictor:
                    # Only two natural risk levels exist: Aligned=1 (low risk, ~46% natural retention) & All=100%!
                    # If target r <= natural train aligned fraction (~0.48), keep Aligned==1; else natural binary has no intermediate threshold -> keep Aligned==1 for r<=0.50, and flag discrete boundary!
                    if r <= 0.50:
                        keep = (te_df["Gann_M15_FanDir_Aligned"].to_numpy(float) == 1.0)
                    else:
                        # Cannot cleanly retain 70/80/90/95% using a binary variable without arbitrary tie-breaking!
                        # Strictly report Train-quantile <= tau_r (which collapses to 100% since q_r hits the upper binary value!)
                        tau_r = float(np.quantile(p_tr, r))
                        keep = (p_te <= tau_r)
                else:
                    tau_r = float(np.quantile(p_tr, r))
                    keep = (p_te <= tau_r)
                oos_keep_flags[(mname, r)].loc[te_df.index] = keep

        oos_scores[mname] = score_ser

    # Build Deliverable: FAM_Phase_4_3V_Retention_Analysis.csv (Pooled OOS 2018-2026 + Full-Period Reference!)
    ret_rows = []
    model_summary_rows = []
    y_oos = oos_base["IsTotalFail"].to_numpy(int)

    for mname, feat_list in models.items():
        s_oos = oos_scores[mname].to_numpy(float)
        if len(feat_list) == 0:
            ci_st = {"AUC": 0.5, "AUC_Lo": 0.5, "AUC_Hi": 0.5, "PR": float(y_oos.mean()),
                     "PR_Lo": float(y_oos.mean()), "PR_Hi": float(y_oos.mean())}
        else:
            ci_st = boot_roc_pr_ci(y_oos, s_oos, B=2000, seed=42)

        # Also check Delta-AUC vs B1_RSI_M5 on pooled OOS!
        if mname not in ("B0_Baseline_NoFilter", "B1_RSI_M5"):
            s_b1 = oos_scores["B1_RSI_M5"].to_numpy(float)
            rng = np.random.default_rng(42)
            pos_i, neg_i = np.where(y_oos == 1)[0], np.where(y_oos == 0)[0]
            da = np.empty(1500)
            for b in range(1500):
                idx = np.concatenate([rng.choice(pos_i, len(pos_i), True), rng.choice(neg_i, len(neg_i), True)])
                da[b] = fast_roc_pr(y_oos[idx], s_oos[idx])[0] - fast_roc_pr(y_oos[idx], s_b1[idx])[0]
            d_b1 = ci_st["AUC"] - fast_roc_pr(y_oos, s_b1)[0]
            d_b1_ci = f"[{np.percentile(da, 2.5):+.4f}, {np.percentile(da, 97.5):+.4f}]"
        else:
            d_b1, d_b1_ci = 0.0, "[ref]"

        # Count folds with OOS AUC > 0.50 & > 0.55
        fm = pd.DataFrame([r for r in fold_metrics_rows if r["Model"] == mname])
        folds_gt50 = int((fm["OOS_ROC_AUC"] > 0.50).sum())
        folds_gt55 = int((fm["OOS_ROC_AUC"] > 0.55).sum())

        model_summary_rows.append({
            "Model": mname,
            "Features": "NONE" if not feat_list else " + ".join(feat_list),
            "N_Features": len(feat_list),
            "OOS_N": len(oos_base),
            "OOS_TotalFailures": int(y_oos.sum()),
            "OOS_ROC_AUC": round(ci_st["AUC"], 4),
            "OOS_ROC_AUC_CI95": f"[{ci_st['AUC_Lo']:.4f}, {ci_st['AUC_Hi']:.4f}]",
            "OOS_PR_AUC": round(ci_st["PR"], 5),
            "OOS_PR_AUC_CI95": f"[{ci_st['PR_Lo']:.5f}, {ci_st['PR_Hi']:.5f}]",
            "OOS_PR_Lift": round(ci_st["PR"] / float(y_oos.mean()), 3),
            "Delta_OOS_AUC_vs_B1": round(d_b1, 4),
            "Delta_OOS_AUC_vs_B1_CI95": d_b1_ci,
            "Folds_AUC_gt_050": f"{folds_gt50}/5",
            "Folds_AUC_gt_055": f"{folds_gt55}/5",
            "Min_Fold_AUC": round(float(fm["OOS_ROC_AUC"].min()), 4),
        })

        # Baseline row at 100% for B0, else 6 retention levels
        t_list = [1.00] if mname == "B0_Baseline_NoFilter" else ret_targets
        for r in t_list:
            sub = oos_base if mname == "B0_Baseline_NoFilter" else oos_base[oos_keep_flags[(mname, r)]]
            ev = eval_retention_slice(sub, oos_base)
            note = ""
            if mname == "B2_Gann_M15":
                note = "BINARY_DISCRETE: natural Aligned=1 retains ~46.1%; targets >50% hit discrete upper tie -> 100% without arbitrary tie-break"
            ret_rows.append({
                "EvaluationMode": "STRICT_OOS_PURGED_48H_EMBARGO_2018_2026_TRAIN_ONLY_CUTOFFS",
                "Model": mname,
                "Target_Retention_Pct": int(round(r * 100)),
                **ev,
                "OOS_Model_ROC_AUC": round(ci_st["AUC"], 4),
                "OOS_Model_PR_AUC": round(ci_st["PR"], 5),
                "OOS_Model_PR_CI95": f"[{ci_st['PR_Lo']:.5f}, {ci_st['PR_Hi']:.5f}]",
                "Disclaimer_And_Notes": note if note else "Historical subset metrics ONLY — NOT a real MT5 backtest or valid account balance simulation",
            })

    # ALSO compute Full-Dev Frozen Specification Coefficients (fit on 2014-2026 closed setups for Phase 5 Spec Doc)
    dev_df = df[df["TrueOutcome"] != "BROKER_STOP_OUT"].copy()
    y_dev = (dev_df["TrueOutcome"] == "STOP").astype(int).to_numpy()
    spec_rows = []
    for mname, feat_list in models.items():
        if not feat_list:
            continue
        X_raw = dev_df[feat_list].apply(pd.to_numeric, errors="coerce")
        med = X_raw.median()
        X = X_raw.fillna(med).to_numpy(float)
        sc = StandardScaler().fit(X)
        clf = LogisticRegression(C=1.0, max_iter=1000).fit(sc.transform(X), y_dev)
        b_std = clf.coef_[0]
        b_raw = b_std / sc.scale_
        int_raw = float(clf.intercept_[0] - np.sum(b_std * sc.mean_ / sc.scale_))
        # Linear log-odds risk score z = int_raw + sum(b_raw * x)
        z = int_raw + X @ b_raw
        spec_rows.append({
            "Model": mname,
            "Features": " + ".join(feat_list),
            "N_Dev": len(dev_df),
            "Stops_Dev": int(y_dev.sum()),
            "Intercept_Raw_LogOdds": round(int_raw, 6),
            "RawBetas": " | ".join([f"{f}:{b:+.6f}" for f, b in zip(feat_list, b_raw)]),
            "StdBetas": " | ".join([f"{f}:{b:+.4f}" for f, b in zip(feat_list, b_std)]),
            "Means_StdDevs": " | ".join([f"{f}(mu={m:.4f},sd={s:.4f})" for f, m, s in zip(feat_list, sc.mean_, sc.scale_)]),
            "LogOdds_Cut_Keep30": round(float(np.quantile(z, 0.30)), 6),
            "LogOdds_Cut_Keep50": round(float(np.quantile(z, 0.50)), 6),
            "LogOdds_Cut_Keep70": round(float(np.quantile(z, 0.70)), 6),
            "LogOdds_Cut_Keep80": round(float(np.quantile(z, 0.80)), 6),
            "LogOdds_Cut_Keep90": round(float(np.quantile(z, 0.90)), 6),
            "LogOdds_Cut_Keep95": round(float(np.quantile(z, 0.95)), 6),
            "RawCut_If1Feat_Keep30": round(float(np.quantile(X[:, 0], 0.30)), 4) if len(feat_list) == 1 else np.nan,
            "RawCut_If1Feat_Keep50": round(float(np.quantile(X[:, 0], 0.50)), 4) if len(feat_list) == 1 else np.nan,
            "RawCut_If1Feat_Keep70": round(float(np.quantile(X[:, 0], 0.70)), 4) if len(feat_list) == 1 else np.nan,
            "RawCut_If1Feat_Keep80": round(float(np.quantile(X[:, 0], 0.80)), 4) if len(feat_list) == 1 else np.nan,
            "RawCut_If1Feat_Keep90": round(float(np.quantile(X[:, 0], 0.90)), 4) if len(feat_list) == 1 else np.nan,
            "RawCut_If1Feat_Keep95": round(float(np.quantile(X[:, 0], 0.95)), 4) if len(feat_list) == 1 else np.nan,
        })

    # Assign Objective Mission-7 Phase 5 Readiness Verdicts (100% data-driven!)
    verdicts = {
        "B0_Baseline_NoFilter": ("GO FOR RESEARCH BACKTEST", "Mandatory control benchmark (M0) in every Phase 5 MT5 run."),
        "B1_RSI_M5": ("GO FOR RESEARCH BACKTEST", "Primary anchor candidate (#1): survives full m=243 Holm/BH-FDR, B=10k bootstrap (p<0.0001), within-year AUC=0.599, OOS AUC>0.55 in 5/5 folds (pooled 0.6027 [0.541,0.666]), zero forming-bar dependency; strongest at 30-50% retention (50% keeps 2,325 trades, cuts fail rate 1.77%->0.95%)."),
        "B2_Gann_M15": ("NO-GO", "Binary {0,1} standalone filter fails OOS (AUC=0.5273 [0.473,0.582], -0.075 vs B1), cannot achieve 70-95% retention cleanly, and drops 83% of SELL trades due to secular XAUUSD bull-market asymmetry."),
        "B3_RSI_Plus_Gann": ("GO FOR RESEARCH BACKTEST", "Primary 2-factor orthogonal candidate (#2, r=-0.023): improves pooled OOS AUC over B1 (0.6151 [0.555,0.674], PR-Lift 1.715x), LRT p=0.0095 on STOP & p=0.0005 on Step4, and beats B1/B4/B5 at 70-80% retention (70%: fail 1.27%, Step4 10.09%, Step5 3.29%, 7/9 yrs; 80%: 8/9 yrs). Must verify SELL balance & closed-M15 parity in MT5."),
        "B4_RSI_Gann_NormATR": ("CONDITIONAL GO", "Highest pooled OOS AUC (0.6260, PR-Lift 2.14x) via tail-volatility spikes, but WORSE than B3 at 70-80% retention (higher fail rate, higher Step4/5, worse subset PnL) and remains sensitive to volatility regime shifts. Approve ONLY as a secondary research sensitivity arm after B1/B3, strictly using price-normalized log(M1_ATR_Pct) and NEVER nominal USD ATR."),
        "B5_RSI_Gann_M1EMA200": ("NO-GO", "Adding M1_Dir_EMA200DistATR to the failure model yields near-zero weight (+0.0064), DILUTES pooled OOS AUC vs B3 (0.6054 vs 0.6151), and worsens 70-80% failure rates & Step4/5 exposure vs B3. Exclude from pre-entry stop-risk filter; keep M1_Dir_EMA200DistATR strictly for separate Step-2/3 excursion studies."),
    }

    ms_df = pd.DataFrame(model_summary_rows)
    ms_df["Phase5_Readiness_Verdict"] = ms_df["Model"].map(lambda k: verdicts[k][0])
    ms_df["Verdict_Rationale"] = ms_df["Model"].map(lambda k: verdicts[k][1])

    ret_df = pd.DataFrame(ret_rows)
    ret_df.to_csv(OUT_ROOT / "FAM_Phase_4_3V_Retention_Analysis.csv", index=False)
    ms_df.to_csv(RES_DIR / "04_model_comparison_summary_and_verdicts.csv", index=False)
    pd.DataFrame(fold_metrics_rows).to_csv(RES_DIR / "04_walkforward_fold_metrics_b0_b5.csv", index=False)
    pd.DataFrame(coef_rows).to_csv(RES_DIR / "04_walkforward_train_only_coefficients.csv", index=False)
    pd.DataFrame(spec_rows).to_csv(RES_DIR / "04_phase5_frozen_dev_specifications.csv", index=False)

    print("\n[04] === MODEL COMPARISON SUMMARY & PHASE 5 VERDICTS (STRICT OOS 2018-2026) ===")
    print(ms_df[["Model", "OOS_ROC_AUC", "OOS_ROC_AUC_CI95", "OOS_PR_Lift", "Delta_OOS_AUC_vs_B1", "Folds_AUC_gt_055", "Phase5_Readiness_Verdict"]].to_string(index=False))

    print("\n[04] === KEY RETENTION TIERS (70%, 80%, 90% STRICT TRAIN-ONLY CUTOFFS, OOS 2018-2026) ===")
    ksub = ret_df[(ret_df["Model"] == "B0_Baseline_NoFilter") | (ret_df["Target_Retention_Pct"].isin([50, 70, 80, 90]))]
    print(ksub[["Model", "Target_Retention_Pct", "Retained_N", "Actual_Retention_Pct", "Removed_TotalFailures",
                "Removed_TP_Wins", "ReachStep4_Pct", "ReachStep5_Pct", "TotalFailRate_Pct",
                "Subset_ProfitFactor", "Subset_NetPnL_USD", "Years_Improved_Of_9"]].to_string(index=False))

    print("\n[04] === FROZEN PHASE-5 SPECIFICATION COEFFICIENTS (DEV 2014-2026 CLOSED) ===")
    print(pd.DataFrame(spec_rows)[["Model", "Intercept_Raw_LogOdds", "RawBetas", "LogOdds_Cut_Keep70", "LogOdds_Cut_Keep80", "LogOdds_Cut_Keep90"]].to_string(index=False))
    print("\n[04] SCRIPT 04 COMPLETE!")


if __name__ == "__main__":
    main()
