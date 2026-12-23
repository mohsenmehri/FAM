"""
r04_filters_adaptive_wf_stats.py
Covers Tasks 8, 9, 10, 11 & Mandatory Deliverable FAM_Filter_Validation.csv:
  - Explicit 3-Tier Evidence Separation:
      TIER 1: Real Backtest Baseline (6,341 setups) + FAM_R33 Concurrency-Gate Audit
      TIER 2: Historical Subset Entry Filters across EXACT realized >=70%, 50-70%, 30-50% Retention Bands
              (plus Rejected-Filter Benchmarks: Raw-D-only, Gann-only, ADX-only, QualityScore-only)
      TIER 3: Hypothetical Adaptive Trade-Management Simulations (Cap-only Price/D-Normalized Lot Sizing <=1.0x,
              De-escalated Martingale Ladder 1-2-3-4-6, Step-4 Cap Audit, Hybrid Architecture)
  - Hardened Phase-2.1 Statistical Validation:
      * Strict IS (2014-2019) vs OOS (2020-2024) vs Parabolic Holdout (2025-2026)
      * Explicit Per-Trade Expectancy ($/Trade) so volume shrinkage is NEVER confused with positive expectancy!
      * CloseTime MaxDD + Event-Driven Overlap Floating DD + R36B Virtual Tail Risk (no-$300-stop margin risk!)
      * Politis-Romano Stationary Bootstrap & MBB sensitivity across L=1, 3, 6, 9, 12 months (B=3,000)
      * White's Reality Check (WRC) & Hansen's SPA across ALL candidate filters on Step4+ Rate, Stop Rate, Total PnL, AND $/Trade Expectancy!
      * Rolling 5y->1y Walk-Forward (2019-2026, 8 folds) + Parameter Perturbation Sensitivity (+/-10%, +/-20%)
"""
from __future__ import annotations

import pathlib
import warnings
import numpy as np
import pandas as pd
import statsmodels.api as sm

from r00_common_loader import (
    bh_fdr,
    closed_max_dd_closetime,
    event_driven_overlap_dd,
    read_smart_csv,
    sample_mbb_indices,
    sample_stationary_bootstrap_indices,
)

warnings.filterwarnings("ignore")


def _fit_is_mtf_risk_score(df: pd.DataFrame) -> np.ndarray:
    """Fit 6-feature logistic P(IsStep4Plus) STRICTLY on IS (2014-2019). Zero leakage."""
    feats = [
        "M15_RSI_Signed",
        "M30_CCI_Signed",
        "M15_BBPos_Signed",
        "DI_AgainstCount",
        "M1_EMA200Dist_Signed",
        "log_Dbps",
    ]
    work = df.copy()
    work["log_Dbps"] = np.log(np.clip(work["D_bps"].values, 0.5, None))
    is_m = work["Year"] <= 2019
    mu = {c: float(work.loc[is_m, c].mean()) for c in feats}
    sd = {c: max(float(work.loc[is_m, c].std()), 1e-6) for c in feats}

    def _design(sub):
        X = pd.DataFrame({"const": 1.0}, index=sub.index)
        for c in feats:
            X[c] = np.clip((sub[c].fillna(mu[c]).values - mu[c]) / sd[c], -5.0, 5.0)
        return X

    mdl = sm.Logit(work.loc[is_m, "IsStep4Plus"].values.astype(float), _design(work.loc[is_m])).fit(disp=False, maxiter=100)
    return mdl.predict(_design(work)).values


def _define_candidate_filters(df: pd.DataFrame) -> list[dict]:
    is_m = (df["Year"] <= 2019).values
    risk_p = _fit_is_mtf_risk_score(df)
    q72_is = float(np.quantile(risk_p[is_m], 0.72))
    q52_is = float(np.quantile(risk_p[is_m], 0.52))
    q32_is = float(np.quantile(risk_p[is_m], 0.32))

    # MTF Counter-Trend Consensus Score (0..5 bad flags)
    bad_score = (
        (df["M15_RSI_Signed"] < -15.0).astype(int)
        + (df["M30_CCI_Signed"] < -120.0).astype(int)
        + (df["M15_BBPos_Signed"] < -0.38).astype(int)
        + (df["DI_AgainstCount"] >= 5).astype(int)
        + (df["TrendAgainstCount"] >= 4).astype(int)
    ).values

    dbps = df["D_bps"].values
    spr_d = df["Spread_over_D"].values
    d_usd = df["D"].values
    tr_ag = df["TrendAgainstCount"].values
    m15_rsi = df["M15_RSI_Signed"].values
    m15_bb = df["M15_BBPos_Signed"].values
    h1_di = df["H1_DI_Signed"].values
    gann_ag = df["Gann_Against_Count"].fillna(3).values
    m15_adx = df["M15_ADX"].fillna(25).values
    qscore = df["QualityScore"].fillna(60).values

    raw_filters = [
        # --- TIER 1 REAL BASELINE ---
        dict(id="F00_BASELINE", name="Baseline (All 6,341 Setups - Unfiltered)", tier="TIER1_REAL_BACKTEST",
             category="Baseline", rule_desc="All 6,341 real MT5 setups (unmodified)", mask=np.ones(len(df), dtype=bool)),

        # --- HIGH RETENTION (>= 70%) CANDIDATES ---
        dict(id="F01_DBPS_FLOOR_4", name="Scale Floor: D_bps >= 4.0", tier="TIER2_HISTORICAL_SUBSET",
             category="Normalized_D", rule_desc="D_bps >= 4.0 (remove extreme micro-D spread traps)", mask=(dbps >= 4.0)),
        dict(id="F02_DBPS_BAND_4_20", name="Scale Band: 4.0 <= D_bps <= 20.0", tier="TIER2_HISTORICAL_SUBSET",
             category="Normalized_D", rule_desc="4.0 <= D_bps <= 20.0 (cut micro-D + parabolic D tails)", mask=(dbps >= 4.0) & (dbps <= 20.0)),
        dict(id="F03_SPREAD_D_045", name="Execution Cost Gate: Spread/D <= 0.45", tier="TIER2_HISTORICAL_SUBSET",
             category="Normalized_D", rule_desc="SpreadToLadderD <= 0.45", mask=(spr_d <= 0.45)),
        dict(id="F04_ANTI_COLLISION_79", name="MTF Anti-Collision (BadFlags <= 3 of 5)", tier="TIER2_HISTORICAL_SUBSET",
             category="MTF_Trend_Guard", rule_desc="<=3 of 5 severe counter-trend flags (M15_RSI<-15, M30_CCI<-120, M15_BB<-0.38, DI_Ag>=5, TrendAg>=4)",
             mask=(bad_score <= 3)),
        dict(id="F05_M15_BB_RSI_SOFT", name="M15 Soft Exhaustion Guard", tier="TIER2_HISTORICAL_SUBSET",
             category="MTF_Trend_Guard", rule_desc="NOT (M15_BBPos_Signed < -0.45 AND M15_RSI_Signed < -15)",
             mask=~((m15_bb < -0.45) & (m15_rsi < -15.0))),
        dict(id="F06_IS_LOGIT_TOP75", name="IS-Frozen MTF Logistic Score (Keep ~78%)", tier="TIER2_HISTORICAL_SUBSET",
             category="IS_Frozen_Model", rule_desc=f"IS(2014-2019) Logit P(Step4+) <= {q72_is:.4f}", mask=(risk_p <= q72_is)),
        dict(id="F07_HYBRID_70_CLEAN", name="Hybrid >=70%: D_bps in [3.5,22] & BadFlags<=3", tier="TIER2_HISTORICAL_SUBSET",
             category="Hybrid_Entry", rule_desc="3.5 <= D_bps <= 22.0 AND BadFlags <= 3 (preserves >70% healthy signals)",
             mask=(dbps >= 3.5) & (dbps <= 22.0) & (bad_score <= 3)),

        # --- BALANCED RETENTION (50% - 70%) CANDIDATES ---
        dict(id="F08_HYBRID_58_SCALE_MTF", name="Hybrid ~58%: D_bps in [4.2,20] & BadFlags<=3", tier="TIER2_HISTORICAL_SUBSET",
             category="Hybrid_Entry", rule_desc="4.2 <= D_bps <= 20.0 AND BadFlags <= 3",
             mask=(dbps >= 4.2) & (dbps <= 20.0) & (bad_score <= 3)),
        dict(id="F09_DBPS_BAND_55_18", name="Balanced Scale Band: 5.5 <= D_bps <= 18.0", tier="TIER2_HISTORICAL_SUBSET",
             category="Normalized_D", rule_desc="5.5 <= D_bps <= 18.0", mask=(dbps >= 5.5) & (dbps <= 18.0)),
        dict(id="F10_SPREAD_D_032", name="Tight Spread Gate: Spread/D <= 0.32", tier="TIER2_HISTORICAL_SUBSET",
             category="Normalized_D", rule_desc="SpreadToLadderD <= 0.32", mask=(spr_d <= 0.32)),
        dict(id="F11_MTF_GUARD_68", name="MTF Guard (BadFlags <= 2 of 5)", tier="TIER2_HISTORICAL_SUBSET",
             category="MTF_Trend_Guard", rule_desc="<=2 of 5 counter-trend flags", mask=(bad_score <= 2)),
        dict(id="F12_IS_LOGIT_TOP55", name="IS-Frozen MTF Logistic Score (Keep ~59%)", tier="TIER2_HISTORICAL_SUBSET",
             category="IS_Frozen_Model", rule_desc=f"IS(2014-2019) Logit P(Step4+) <= {q52_is:.4f}", mask=(risk_p <= q52_is)),
        dict(id="F13_MTF_PULLBACK_50", name="MTF Pullback Alignment (BadFlags <= 1)", tier="TIER2_HISTORICAL_SUBSET",
             category="MTF_Trend_Guard", rule_desc="<=1 of 5 counter-trend flags (preserves ~50%)", mask=(bad_score <= 1)),

        # --- SELECTIVE / HIGH-PRECISION (30% - 50%) CANDIDATES ---
        dict(id="F14_HYBRID_41_CORE", name="Hybrid ~41%: D_bps in [5.0,19] & BadFlags<=2", tier="TIER2_HISTORICAL_SUBSET",
             category="Hybrid_Entry", rule_desc="5.0 <= D_bps <= 19.0 AND BadFlags <= 2",
             mask=(dbps >= 5.0) & (dbps <= 19.0) & (bad_score <= 2)),
        dict(id="F15_HYBRID_39_SPREAD_MTF", name="Hybrid ~39%: Spread/D<=0.38 & BadFlags<=2 & D_bps<=20", tier="TIER2_HISTORICAL_SUBSET",
             category="Hybrid_Entry", rule_desc="Spread/D <= 0.38 AND BadFlags <= 2 AND D_bps <= 20.0",
             mask=(spr_d <= 0.38) & (bad_score <= 2) & (dbps <= 20.0)),
        dict(id="F16_DBPS_BAND_70_20", name="Wide Scale Band: 7.0 <= D_bps <= 20.0", tier="TIER2_HISTORICAL_SUBSET",
             category="Normalized_D", rule_desc="7.0 <= D_bps <= 20.0", mask=(dbps >= 7.0) & (dbps <= 20.0)),
        dict(id="F17_IS_LOGIT_TOP35", name="IS-Frozen MTF Logistic Score (Keep ~39%)", tier="TIER2_HISTORICAL_SUBSET",
             category="IS_Frozen_Model", rule_desc=f"IS(2014-2019) Logit P(Step4+) <= {q32_is:.4f}", mask=(risk_p <= q32_is)),
        dict(id="F18_HYBRID_35_STRICT", name="Hybrid ~35%: D_bps in [4.5,20] & BadFlags<=1", tier="TIER2_HISTORICAL_SUBSET",
             category="Hybrid_Entry", rule_desc="4.5 <= D_bps <= 20.0 AND BadFlags <= 1 (exact >=30% high-precision band)",
             mask=(dbps >= 4.5) & (dbps <= 20.0) & (bad_score <= 1)),
        dict(id="F19_HYBRID_31_TREND_H1", name="Hybrid ~31%: D_bps in [5.0,20] & TrendAg<=4 & H1_DI>=-15 & M15_RSI>=-12",
             tier="TIER2_HISTORICAL_SUBSET", category="Hybrid_Entry",
             rule_desc="5.0<=D_bps<=20.0 & TrendAgainst<=4 & H1_DI_Signed>=-15 & M15_RSI_Signed>=-12",
             mask=(dbps >= 5.0) & (dbps <= 20.0) & (tr_ag <= 4) & (h1_di >= -15.0) & (m15_rsi >= -12.0)),

        # --- EXPLICIT BENCHMARKS OF REJECTED HYPOTHESES ---
        dict(id="F20_REJ_RAW_D_USD_1", name="[REJECTED TEST] Raw Dollar D >= $1.00 (Unnormalized)",
             tier="TIER2_HISTORICAL_SUBSET", category="Rejected_Hypothesis",
             rule_desc="Raw D >= $1.00 (breaks scale invariance across $1170->$5400 gold: retains 14% in 2014-19 vs 99% in 2025-26!)",
             mask=(d_usd >= 1.00)),
        dict(id="F21_REJ_GANN_ONLY", name="[REJECTED TEST] Gann Fan Guard (Gann_Against <= 3)",
             tier="TIER2_HISTORICAL_SUBSET", category="Rejected_Hypothesis",
             rule_desc="Gann_Against_Count <= 3 (zero Step4+ edge; p=0.55)", mask=(gann_ag <= 3)),
        dict(id="F22_REJ_ADX_ONLY", name="[REJECTED TEST] Unsigned ADX Guard (M15_ADX <= 30)",
             tier="TIER2_HISTORICAL_SUBSET", category="Rejected_Hypothesis",
             rule_desc="M15_ADX <= 30 (direction-blind ADX filter; p=0.29)", mask=(m15_adx <= 30.0)),
        dict(id="F23_REJ_QSCORE_HIGH", name="[REJECTED TEST] Divergence QualityScore >= 65",
             tier="TIER2_HISTORICAL_SUBSET", category="Rejected_Hypothesis",
             rule_desc="DivergenceCandidates QualityScore >= 65 (HARMFUL: selects sharp falling knives!)", mask=(qscore >= 65.0)),
    ]

    # Assign exact realized RetentionBand automatically so labels are 100% honest!
    for f in raw_filters:
        ret = 100.0 * float(f["mask"].mean())
        if f["id"] == "F00_BASELINE":
            f["band"] = "100%_Baseline"
        elif f["category"] == "Rejected_Hypothesis":
            f["band"] = "Rejected_Benchmark"
        elif ret >= 70.0:
            f["band"] = "Band_>=70%"
        elif ret >= 50.0:
            f["band"] = "Band_50_70%"
        elif ret >= 30.0:
            f["band"] = "Band_30_50%"
        else:
            f["band"] = "Band_<30%"
    return raw_filters


def _eval_subset(sub: pd.DataFrame, total_n: int) -> dict:
    n = len(sub)
    if n == 0:
        return dict(N=0, Ret=0, S4=0, S5=0, St=0, StCnt=0, Net=0, Exp=0, PF=0, CDD=0, FDD=0, R36_Med=0, R36_Worst=0, R36_Breach10k=0)
    s4 = 100.0 * sub["IsStep4Plus"].mean()
    s5 = 100.0 * sub["IsStep5"].mean()
    st = 100.0 * sub["IsStop"].mean()
    net = float(sub["NetPnL_True"].sum())
    gp = float(sub.loc[sub["NetPnL_True"] > 0, "NetPnL_True"].sum())
    gl = float(-sub.loc[sub["NetPnL_True"] < 0, "NetPnL_True"].sum())
    pf = gp / gl if gl > 0 else np.inf
    cdd, _ = closed_max_dd_closetime(sub)
    fdd, _ = event_driven_overlap_dd(sub)
    r36 = pd.to_numeric(sub.loc[sub["IsStop"] == 1, "R36B_MinGross"], errors="coerce").dropna()
    return dict(
        N=n,
        Ret=round(100.0 * n / max(total_n, 1), 2),
        S4=round(s4, 2),
        S5=round(s5, 2),
        St=round(st, 2),
        StCnt=int(sub["IsStop"].sum()),
        Net=round(net, 2),
        Exp=round(net / n, 3),
        PF=round(pf, 3),
        CDD=round(cdd, 2),
        FDD=round(fdd, 2),
        R36_Med=round(float(r36.median()), 2) if len(r36) else 0.0,
        R36_Worst=round(float(r36.min()), 2) if len(r36) else 0.0,
        R36_Breach10k=int((r36 <= -8000.0).sum()) if len(r36) else 0,
    )


def _monthly_panel_and_bootstrap_wrc_spa(df: pd.DataFrame, filters: list[dict], B: int = 3000, seed: int = 20261223) -> tuple[pd.DataFrame, pd.DataFrame]:
    months = sorted(df["CloseYearMonth"].unique())
    T = len(months)
    m_to_i = {m: i for i, m in enumerate(months)}
    m_idx = df["CloseYearMonth"].map(m_to_i).values

    pnl_all = df["NetPnL_True"].values
    s4_all = df["IsStep4Plus"].values.astype(float)
    st_all = df["IsStop"].values.astype(float)

    def _monthly_series(mask):
        pnl_m = np.bincount(m_idx[mask], weights=pnl_all[mask], minlength=T)
        n_m = np.bincount(m_idx[mask], minlength=T).astype(float)
        s4_m = np.bincount(m_idx[mask], weights=s4_all[mask], minlength=T)
        st_m = np.bincount(m_idx[mask], weights=st_all[mask], minlength=T)
        return pnl_m, n_m, s4_m, st_m

    base_pnl, base_n, base_s4, base_st = _monthly_series(filters[0]["mask"])
    cand_filters = filters[1:]
    M = len(cand_filters)

    D_pnl = np.zeros((T, M))
    D_exp = np.zeros((T, M))
    D_s4rate = np.zeros((T, M))
    D_strate = np.zeros((T, M))
    C_pnl = np.zeros((T, M))
    C_n = np.zeros((T, M))
    C_s4 = np.zeros((T, M))
    C_st = np.zeros((T, M))

    b_exp_m = np.where(base_n > 0, base_pnl / np.maximum(base_n, 1), 0.0)
    b_s4r_m = np.where(base_n > 0, base_s4 / np.maximum(base_n, 1), 0.0)
    b_str_m = np.where(base_n > 0, base_st / np.maximum(base_n, 1), 0.0)

    for j, f in enumerate(cand_filters):
        p_m, n_m, s4_m, st_m = _monthly_series(f["mask"])
        D_pnl[:, j] = p_m - base_pnl
        C_pnl[:, j] = p_m
        C_n[:, j] = n_m
        C_s4[:, j] = s4_m
        C_st[:, j] = st_m

        f_exp_m = np.where(n_m > 0, p_m / np.maximum(n_m, 1), b_exp_m)
        D_exp[:, j] = f_exp_m - b_exp_m  # $/Trade improvement (>0 = genuinely better per-trade expectancy!)
        f_s4r = np.where(n_m > 0, s4_m / np.maximum(n_m, 1), b_s4r_m)
        D_s4rate[:, j] = 100.0 * (b_s4r_m - f_s4r)
        f_str = np.where(n_m > 0, st_m / np.maximum(n_m, 1), b_str_m)
        D_strate[:, j] = 100.0 * (b_str_m - f_str)

    rng = np.random.default_rng(seed)
    boot_rows = []
    wrc_spa_rows = []

    base_exp_obs = float(base_pnl.sum() / base_n.sum())
    base_s4_obs = float(100.0 * base_s4.sum() / base_n.sum())
    base_st_obs = float(100.0 * base_st.sum() / base_n.sum())

    for L in [1, 3, 6, 9, 12]:
        idx_sb = sample_stationary_bootstrap_indices(T, L, B, rng)
        idx_mbb = sample_mbb_indices(T, L, B, rng)

        for scheme, idx in [("StationaryBootstrap", idx_sb), ("MovingBlockBootstrap", idx_mbb)]:
            b_n_boot = base_n[idx].sum(axis=1)
            b_pnl_boot = base_pnl[idx].sum(axis=1)
            b_exp_boot = b_pnl_boot / np.maximum(b_n_boot, 1.0)
            b_s4_boot = 100.0 * base_s4[idx].sum(axis=1) / np.maximum(b_n_boot, 1.0)
            b_st_boot = 100.0 * base_st[idx].sum(axis=1) / np.maximum(b_n_boot, 1.0)

            for j, f in enumerate(cand_filters):
                dpnl_b = D_pnl[:, j][idx].sum(axis=1)
                fn_b = C_n[:, j][idx].sum(axis=1)
                f_exp_b = C_pnl[:, j][idx].sum(axis=1) / np.maximum(fn_b, 1.0)
                dexp_b = f_exp_b - b_exp_boot
                ds4_b = b_s4_boot - 100.0 * C_s4[:, j][idx].sum(axis=1) / np.maximum(fn_b, 1.0)
                dst_b = b_st_boot - 100.0 * C_st[:, j][idx].sum(axis=1) / np.maximum(fn_b, 1.0)
                boot_rows.append({
                    "EvidenceTier": "TIER2_BLOCK_BOOTSTRAP_SENSITIVITY",
                    "FilterID": f["id"],
                    "Scheme": scheme,
                    "BlockLen_Months": L,
                    "DeltaNetPnL_Obs": round(float(D_pnl[:, j].sum()), 2),
                    "DeltaNetPnL_CI05": round(float(np.quantile(dpnl_b, 0.025)), 2),
                    "DeltaNetPnL_CI95": round(float(np.quantile(dpnl_b, 0.975)), 2),
                    "DeltaNetPnL_p_OneSided": round(float(np.mean(dpnl_b <= 0.0)), 4),
                    "DeltaExpPerTrade_Obs": round(float(C_pnl[:, j].sum() / max(C_n[:, j].sum(), 1) - base_exp_obs), 3),
                    "DeltaExpPerTrade_CI05": round(float(np.quantile(dexp_b, 0.025)), 3),
                    "DeltaExpPerTrade_CI95": round(float(np.quantile(dexp_b, 0.975)), 3),
                    "DeltaExpPerTrade_p_OneSided": round(float(np.mean(dexp_b <= 0.0)), 4),
                    "DeltaStep4Pct_Obs": round(base_s4_obs - float(100.0 * C_s4[:, j].sum() / max(C_n[:, j].sum(), 1)), 3),
                    "DeltaStep4Pct_CI05": round(float(np.quantile(ds4_b, 0.025)), 3),
                    "DeltaStep4Pct_CI95": round(float(np.quantile(ds4_b, 0.975)), 3),
                    "DeltaStep4Pct_p_OneSided": round(float(np.mean(ds4_b <= 0.0)), 4),
                    "DeltaStopPct_Obs": round(base_st_obs - float(100.0 * C_st[:, j].sum() / max(C_n[:, j].sum(), 1)), 3),
                    "DeltaStopPct_CI05": round(float(np.quantile(dst_b, 0.025)), 3),
                    "DeltaStopPct_CI95": round(float(np.quantile(dst_b, 0.975)), 3),
                    "DeltaStopPct_p_OneSided": round(float(np.mean(dst_b <= 0.0)), 4),
                })

        if L in (6, 12):
            for obj_name, D_mat in [
                ("Monthly_Step4Plus_Rate_Reduction_pp", D_s4rate),
                ("Monthly_Expectancy_PerTrade_USD", D_exp),
                ("Monthly_Stop_Rate_Reduction_pp", D_strate),
                ("Monthly_Total_NetPnL_USD_InclVolumeShrink", D_pnl),
            ]:
                d_bar = D_mat.mean(axis=0)
                omega_hat = np.sqrt(np.maximum(D_mat.var(axis=0, ddof=1), 1e-12))
                best_j = int(np.argmax(d_bar))
                t_obs_wrc = float(np.sqrt(T) * np.max(d_bar))
                t_obs_spa = float(np.max(np.sqrt(T) * d_bar / omega_hat))

                D_boot_mean = np.empty((B, M))
                for j in range(M):
                    D_boot_mean[:, j] = D_mat[:, j][idx_sb].mean(axis=1)

                Z_wrc = np.sqrt(T) * (D_boot_mean - d_bar[None, :])
                p_wrc = float(np.mean(np.max(Z_wrc, axis=1) >= t_obs_wrc))

                thresh = -np.sqrt(2.0 * np.log(max(np.log(T), 1.5)))
                mu_c = np.where((np.sqrt(T) * d_bar / omega_hat) <= thresh, d_bar, 0.0)
                Z_spa_c = np.sqrt(T) * (D_boot_mean - d_bar[None, :] + mu_c[None, :]) / omega_hat[None, :]
                p_spa_c = float(np.mean(np.maximum(0.0, np.max(Z_spa_c, axis=1)) >= max(0.0, t_obs_spa)))

                Z_spa_u = np.sqrt(T) * (D_boot_mean - d_bar[None, :]) / omega_hat[None, :]
                p_spa_u = float(np.mean(np.maximum(0.0, np.max(Z_spa_u, axis=1)) >= max(0.0, t_obs_spa)))

                wrc_spa_rows.append({
                    "EvidenceTier": "TIER2_MULTIPLE_TESTING_WRC_SPA",
                    "Objective": obj_name,
                    "BlockLen_Months": L,
                    "M_TestedFilters": M,
                    "BestFilterID": cand_filters[best_j]["id"],
                    "BestMonthlyMean_Obs": round(float(d_bar[best_j]), 4),
                    "WRC_p": round(p_wrc, 4),
                    "Hansen_SPA_Consistent_p": round(p_spa_c, 4),
                    "Hansen_SPA_Upper_p": round(p_spa_u, 4),
                    "Passes_005_SPA": "YES" if p_spa_c < 0.05 else "NO",
                })

    return pd.DataFrame(boot_rows), pd.DataFrame(wrc_spa_rows)


def _run_rolling_walk_forward_and_sensitivity(df: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    feats = ["M15_RSI_Signed", "M30_CCI_Signed", "M15_BBPos_Signed", "DI_AgainstCount", "M1_EMA200Dist_Signed", "log_Dbps"]
    work = df.copy()
    work["log_Dbps"] = np.log(np.clip(work["D_bps"].values, 0.5, None))

    wf_rows = []
    for test_yr in range(2019, 2027):
        tr = work[(work["Year"] >= test_yr - 5) & (work["Year"] <= test_yr - 1)]
        te = work[work["Year"] == test_yr]
        if len(te) == 0:
            continue
        mu = {c: float(tr[c].mean()) for c in feats}
        sd = {c: max(float(tr[c].std()), 1e-6) for c in feats}

        def _X(sub):
            X = pd.DataFrame({"const": 1.0}, index=sub.index)
            for c in feats:
                X[c] = np.clip((sub[c].fillna(mu[c]).values - mu[c]) / sd[c], -5.0, 5.0)
            return X

        mdl = sm.Logit(tr["IsStep4Plus"].values.astype(float), _X(tr)).fit(disp=False, maxiter=100)
        p_tr = mdl.predict(_X(tr)).values
        p_te = mdl.predict(_X(te)).values

        base_s4 = 100.0 * te["IsStep4Plus"].mean()
        base_s5 = 100.0 * te["IsStep5"].mean()
        base_st = 100.0 * te["IsStop"].mean()
        base_net = float(te["NetPnL_True"].sum())
        base_exp = base_net / len(te)

        for q_keep, label in [(0.75, "WF_Keep75%"), (0.55, "WF_Keep55%"), (0.35, "WF_Keep35%")]:
            cut = float(np.quantile(p_tr, q_keep))
            sub = te[p_te <= cut]
            s_net = float(sub["NetPnL_True"].sum())
            wf_rows.append({
                "EvidenceTier": "TIER2_ROLLING_WALK_FORWARD_OOS",
                "TrainWindow": f"{test_yr-5}-{test_yr-1}",
                "TestYear": test_yr,
                "TargetBand": label,
                "Base_N": len(te),
                "Kept_N": len(sub),
                "Realized_Ret_Pct": round(100.0 * len(sub) / len(te), 1),
                "Base_Step4Plus_Pct": round(base_s4, 2),
                "OOS_Step4Plus_Pct": round(100.0 * sub["IsStep4Plus"].mean(), 2) if len(sub) else np.nan,
                "Delta_Step4Plus_pp": round(base_s4 - (100.0 * sub["IsStep4Plus"].mean() if len(sub) else base_s4), 2),
                "Base_Step5_Pct": round(base_s5, 2),
                "OOS_Step5_Pct": round(100.0 * sub["IsStep5"].mean(), 2) if len(sub) else np.nan,
                "Base_Stop_Pct": round(base_st, 2),
                "OOS_Stop_Pct": round(100.0 * sub["IsStop"].mean(), 2) if len(sub) else np.nan,
                "Base_ExpPerTrade": round(base_exp, 3),
                "OOS_ExpPerTrade": round(s_net / len(sub), 3) if len(sub) else np.nan,
                "Base_NetPnL": round(base_net, 2),
                "OOS_NetPnL": round(s_net, 2),
            })

    oos = df[df["Year"] >= 2020]
    base_oos_s4 = 100.0 * oos["IsStep4Plus"].mean()
    base_oos_st = 100.0 * oos["IsStop"].mean()
    base_oos_exp = float(oos["NetPnL_True"].sum() / len(oos))
    sens_rows = []
    sweeps = [
        ("D_bps_Floor", [3.0, 3.5, 4.0, 4.5, 5.0, 5.5, 6.5], lambda d, v: d["D_bps"] >= v),
        ("D_bps_Ceiling", [15.0, 17.0, 19.0, 20.0, 22.0, 25.0], lambda d, v: d["D_bps"] <= v),
        ("Spread_over_D_Max", [0.25, 0.30, 0.35, 0.40, 0.45, 0.50], lambda d, v: d["Spread_over_D"] <= v),
        ("M15_RSI_Signed_Min", [-20.0, -18.0, -15.0, -12.0, -10.0, -8.0], lambda d, v: d["M15_RSI_Signed"] >= v),
        ("M30_CCI_Signed_Min", [-160.0, -140.0, -120.0, -100.0, -80.0], lambda d, v: d["M30_CCI_Signed"] >= v),
        ("TrendAgainst_Max", [2, 3, 4, 5], lambda d, v: d["TrendAgainstCount"] <= v),
    ]
    for pname, vals, fn in sweeps:
        for v in vals:
            sub = oos[fn(oos, v)]
            sens_rows.append({
                "EvidenceTier": "TIER2_PARAMETER_SENSITIVITY_OOS_2020_2026",
                "Parameter": pname,
                "Threshold": v,
                "OOS_Ret_Pct": round(100.0 * len(sub) / len(oos), 2),
                "OOS_Step4Plus_Pct": round(100.0 * sub["IsStep4Plus"].mean(), 2),
                "Delta_Step4Plus_pp": round(base_oos_s4 - 100.0 * sub["IsStep4Plus"].mean(), 2),
                "OOS_Step5_Pct": round(100.0 * sub["IsStep5"].mean(), 2),
                "OOS_Stop_Pct": round(100.0 * sub["IsStop"].mean(), 2),
                "Delta_Stop_pp": round(base_oos_st - 100.0 * sub["IsStop"].mean(), 2),
                "OOS_ExpPerTrade": round(float(sub["NetPnL_True"].sum() / len(sub)), 3),
                "Delta_ExpPerTrade": round(float(sub["NetPnL_True"].sum() / len(sub)) - base_oos_exp, 3),
                "OOS_NetPnL_USD": round(float(sub["NetPnL_True"].sum()), 2),
            })

    return pd.DataFrame(wf_rows), pd.DataFrame(sens_rows)


def _run_tier3_adaptive_simulations(df: pd.DataFrame, data_root: pathlib.Path, filters_map: dict) -> pd.DataFrame:
    """
    Task 8 & Task 11 (TIER 3 — STRICTLY HYPOTHETICAL SIMULATION!):
    Uses exact sign of MAEMoney (negative USD) and CAP-ONLY lot de-risking (<= 1.0x, NEVER upscaling leverage!).
    """
    pos = read_smart_csv(
        data_root / "PositionOpenDataset_XAUUSD.csv",
        usecols=["SetupID", "StepNo", "FillPrice", "PositionRealizedProfit", "SetupFinalEvent", "SetupFinalStop"],
    )
    piv_pnl = pos.pivot_table(index="SetupID", columns="StepNo", values="PositionRealizedProfit", aggfunc="sum", fill_value=0.0)
    for k in range(1, 6):
        if k not in piv_pnl.columns:
            piv_pnl[k] = 0.0
    piv_pnl = piv_pnl.reindex(df["SetupID"].values, fill_value=0.0)

    base_w = np.array([1.0, 2.0, 4.0, 8.0, 16.0])
    step_pnls = piv_pnl[[1, 2, 3, 4, 5]].values
    cens_mask = (df["IsCensored"] == 1).values
    # MAEMoney is negative in RX_Labels; convert to positive adverse excursion magnitude!
    mae_mag = np.abs(pd.to_numeric(df["MAEMoney"], errors="coerce").fillna(0.0).values)
    r36_min = pd.to_numeric(df["R36B_MinGross"], errors="coerce").values  # negative USD
    d_usd = df["D"].values
    price = df["FillPrice"].values
    is_stop = (df["IsStop"] == 1).values
    is_2526 = (df["Year"] >= 2025).values
    max_st = df["MaxStep"].values.astype(int)
    cum_base = np.cumsum(base_w)

    sim_rows = []

    def _eval_sim(sim_id: str, name: str, entry_mask: np.ndarray, lot_scale_vec: np.ndarray, step_mult_ratio: np.ndarray,
                  max_step_cap: int | None, assumption_note: str):
        w_eff = step_mult_ratio.copy()
        if max_step_cap is not None:
            for k in range(max_step_cap, 5):
                w_eff[k] = 0.0

        cum_new = np.cumsum(base_w * w_eff)
        depth_ratio = cum_new[np.clip(max_st - 1, 0, 4)] / cum_base[np.clip(max_st - 1, 0, 4)]
        eff_exposure_scale = lot_scale_vec * depth_ratio

        sim_mae_mag = mae_mag * eff_exposure_scale
        # True worst adverse excursion without the $300 research stop comes from tick-by-tick R36B_MinGross
        # (for non-stops, it equals MAEMoney). Check how many stops still cross -$300 under scaled exposure!
        true_peak_dd = np.where(is_stop & np.isfinite(r36_min), np.maximum(np.abs(df["NetPnL_True"].values), np.abs(r36_min)), mae_mag)
        sim_peak_dd = true_peak_dd * eff_exposure_scale
        sim_hit_300 = is_stop & (sim_peak_dd >= 300.0)
        sim_r36 = r36_min * eff_exposure_scale

        # Linearly scaled historical PnL (conservative: keeps stop loss scaled without inventing unverified TP recoveries)
        sim_pnl = (step_pnls * w_eff[None, :]).sum(axis=1) * lot_scale_vec
        sim_pnl[cens_mask] = df.loc[cens_mask, "NetPnL_True"].values * lot_scale_vec[cens_mask]

        m = entry_mask
        sub_pnl = sim_pnl[m]
        sub_mae = sim_mae_mag[m]
        sub_r36 = sim_r36[m & is_stop]
        sub_r36 = sub_r36[np.isfinite(sub_r36)]
        n_2526 = int((m & is_2526).sum())
        sub_2526_hit300 = int(sim_hit_300[m & is_2526].sum())

        tmp = pd.DataFrame({"CloseTime_dt": df["CloseTime_dt"].values[m], "SimPnL": sub_pnl})
        grp = tmp.groupby("CloseTime_dt", sort=True)["SimPnL"].sum().values
        eq = np.concatenate([[10000.0], 10000.0 + np.cumsum(grp)])
        cdd = float(np.max(np.maximum.accumulate(eq) - eq)) if len(eq) else 0.0

        gp = float(sub_pnl[sub_pnl > 0].sum())
        gl = float(-sub_pnl[sub_pnl < 0].sum())

        sim_rows.append({
            "EvidenceTier": "TIER3_HYPOTHETICAL_SIMULATION",
            "SimID": sim_id,
            "Description": name,
            "Retention_Pct": round(100.0 * m.mean(), 2),
            "N_Setups": int(m.sum()),
            "Est_Cross300_Stops_All": int(sim_hit_300[m].sum()),
            "Est_Cross300_Rate_2025_2026_Pct": round(100.0 * sub_2526_hit300 / max(n_2526, 1), 2),
            "Scaled_NetPnL_USD": round(float(sub_pnl.sum()), 2),
            "Scaled_ExpPerTrade_USD": round(float(sub_pnl.sum() / max(m.sum(), 1)), 3),
            "Scaled_PF": round(gp / gl, 3) if gl > 0 else np.inf,
            "Scaled_CloseTime_MaxDD_USD": round(cdd, 2),
            "Scaled_MAE_P95_USD": round(float(np.quantile(sub_mae, 0.95)), 2),
            "Scaled_R36B_MedVirtualDD_USD": round(float(np.median(sub_r36)), 2) if len(sub_r36) else 0.0,
            "Scaled_R36B_P10VirtualDD_USD": round(float(np.quantile(sub_r36, 0.10)), 2) if len(sub_r36) else 0.0,
            "Scaled_R36B_WorstVirtualDD_USD": round(float(np.min(sub_r36)), 2) if len(sub_r36) else 0.0,
            "Scaled_R36B_Breach_8k_On_10kAcct": int((sub_r36 <= -8000.0).sum()) if len(sub_r36) else 0,
            "Assumption_Limitation": assumption_note,
        })

    all_m = np.ones(len(df), dtype=bool)
    f78_m = filters_map["F06_IS_LOGIT_TOP75"]
    f79_m = filters_map["F02_DBPS_BAND_4_20"]
    f58_m = filters_map["F08_HYBRID_58_SCALE_MTF"]
    f35_m = filters_map["F18_HYBRID_35_STRICT"]

    # Cap-only scale vectors (<= 1.00: NEVER lever up above baseline 1.0x in low-price eras!)
    s_unit = np.ones(len(df))
    s_price_cap = np.clip(1800.0 / price, 0.25, 1.00)     # De-risks gold >$1800 linearly (down to 0.33x at $5,400!)
    s_const_d_cap = np.clip(1.25 / d_usd, 0.10, 1.00)     # Caps dollar risk per D at $1.25 equivalent (down to 0.10x on $12 D!)
    w_base = np.ones(5)
    w_deesc = np.array([1.0, 2.0, 3.0, 4.0, 6.0]) / base_w  # 1-2-3-4-6 (-48.4% peak lot exposure!)

    _eval_sim("T3_00_REF", "Reference Unscaled Baseline (1-2-4-8-16, Fixed 0.01 Base Lot)", all_m, s_unit, w_base, None,
              "Real baseline benchmark (105 research stops, 11 single-trade -$8k virtual margin breaches on $10k acct)")
    _eval_sim("T3_01_PRICE_CAP", "Price-Capped Lot Scaling (LotScale = min(1.0, 1800/GoldPrice))", all_m, s_price_cap, w_base, None,
              "Exact linear PnL/MAE scaling; fixes $1,800->$5,400 parabolic notional drift without upscaling 2014-2019 risk")
    _eval_sim("T3_02_VOLPAR_D_CAP", "Volatility-Parity D-Cap Scaling (LotScale = min(1.0, $1.25/D))", all_m, s_const_d_cap, w_base, None,
              "Exact linear scaling; caps risk per ladder unit D across all volatility regimes (eliminates parabolic Step-3 stops)")
    _eval_sim("T3_03_LADDER_12346", "De-Escalated Ladder Multipliers (1-2-3-4-6 vs 1-2-4-8-16)", all_m, s_unit, w_deesc, None,
              "Hypothetical approximation (-48.4% peak volume 0.31->0.16 lot); actual weighted BE widens slightly -> requires MT5 tick replay")
    _eval_sim("T3_04_VOLPAR_PLUS_12346", "Volatility-Parity D-Cap + De-Escalated Ladder (1-2-3-4-6)", all_m, s_const_d_cap, w_deesc, None,
              "Combined scale-invariant D-cap + 48% peak martingale reduction; requires MT5 tick replay for exact BE/TP")
    _eval_sim("T3_05_CAP_STEP4", "Hard Cap at MaxStep=4 (No Step-5 Doubling, 0.15 Max Lot)", all_m, s_unit, w_base, 4,
              "Counterfactual upper-bound risk cut (-51.6% peak volume); removes 189 Step-5 recoveries -> requires MT5 replay")
    _eval_sim("T3_06_BAND70_F02_VOLPAR", "Band >=70% (F02: 78.9% ret) + Vol-Parity D-Cap + 1-2-3-4-6", f79_m, s_const_d_cap, w_deesc, None,
              "Tier-2 >=70% filter (78.95% ret) + Tier-3 D-cap & de-escalated ladder; requires MT5 tick replay")
    _eval_sim("T3_07_BAND70_F06_VOLPAR", "Band >=70% (F06 Logit: 78.2% ret) + Vol-Parity D-Cap + 1-2-3-4-6", f78_m, s_const_d_cap, w_deesc, None,
              "Tier-2 >=70% IS-frozen model (78.21% ret) + Tier-3 D-cap & de-escalated ladder; requires MT5 tick replay")
    _eval_sim("T3_08_BAND50_F08_VOLPAR", "Band 50-70% (F08 Hybrid: 58.5% ret) + Vol-Parity D-Cap + 1-2-3-4-6", f58_m, s_const_d_cap, w_deesc, None,
              "Tier-2 50-70% filter (58.46% ret) + Tier-3 D-cap & de-escalated ladder; requires MT5 tick replay")
    _eval_sim("T3_09_BAND30_F18_VOLPAR", "Band 30-50% (F18 Strict: 33.8% ret) + Vol-Parity D-Cap + 1-2-3-4-6", f35_m, s_const_d_cap, w_deesc, None,
              "Tier-2 30-50% filter (33.84% ret) + Tier-3 D-cap & de-escalated ladder; requires MT5 tick replay")

    return pd.DataFrame(sim_rows)


def _audit_r33_concurrency(data_root: pathlib.Path) -> pd.DataFrame:
    r33_p = sorted(data_root.glob("FAM_R33_*.csv"))[0]
    r33 = read_smart_csv(r33_p)
    vc = r33["Result"].value_counts().reset_index()
    vc.columns = ["Decision", "Count"]
    vc["Share_Pct"] = (100.0 * vc["Count"] / len(r33)).round(2)
    vc["EvidenceTier"] = "TIER1_REAL_BACKTEST_CONCURRENCY_AUDIT"
    return vc


def run_filters_adaptive_wf_stats(df: pd.DataFrame, data_root: pathlib.Path, out_dir: pathlib.Path, deliv_dir: pathlib.Path) -> dict:
    out_dir.mkdir(parents=True, exist_ok=True)
    deliv_dir.mkdir(parents=True, exist_ok=True)

    filters = _define_candidate_filters(df)
    filters_map = {f["id"]: f["mask"] for f in filters}

    is_m = (df["Year"] <= 2019).values
    oos2024_m = ((df["Year"] >= 2020) & (df["Year"] <= 2024)).values
    hold2526_m = (df["Year"] >= 2025).values
    alloos_m = (df["Year"] >= 2020).values

    # Compute exact baseline reference rates dynamically (ZERO hardcoding!)
    base_is_s4 = float(100.0 * df.loc[is_m, "IsStep4Plus"].mean())
    base_alloos_s4 = float(100.0 * df.loc[alloos_m, "IsStep4Plus"].mean())

    boot_df, wrc_df = _monthly_panel_and_bootstrap_wrc_spa(df, filters, B=3000)
    boot_l6 = boot_df[(boot_df["Scheme"] == "StationaryBootstrap") & (boot_df["BlockLen_Months"] == 6)].set_index("FilterID")
    boot_l12 = boot_df[(boot_df["Scheme"] == "StationaryBootstrap") & (boot_df["BlockLen_Months"] == 12)].set_index("FilterID")

    val_rows = []
    for f in filters:
        m = f["mask"]
        ev_full = _eval_subset(df[m], len(df))
        ev_is = _eval_subset(df[m & is_m], int(is_m.sum()))
        ev_oos24 = _eval_subset(df[m & oos2024_m], int(oos2024_m.sum()))
        ev_hold = _eval_subset(df[m & hold2526_m], int(hold2526_m.sum()))
        ev_alloos = _eval_subset(df[m & alloos_m], int(alloos_m.sum()))

        b6 = boot_l6.loc[f["id"]] if f["id"] in boot_l6.index else None
        b12 = boot_l12.loc[f["id"]] if f["id"] in boot_l12.index else None

        if f["id"] == "F00_BASELINE":
            verdict = "BASELINE_REFERENCE"
        elif f["category"] == "Rejected_Hypothesis":
            verdict = "REJECTED_HYPOTHESIS_BENCHMARK"
        else:
            s4_red_is = base_is_s4 - ev_is["S4"]
            s4_red_oos = base_alloos_s4 - ev_alloos["S4"]
            p_s4_l6 = float(b6["DeltaStep4Pct_p_OneSided"]) if b6 is not None else 1.0
            p_exp_l6 = float(b6["DeltaExpPerTrade_p_OneSided"]) if b6 is not None else 1.0
            if (s4_red_is > 0.3) and (s4_red_oos > 0.4) and (p_s4_l6 < 0.05) and (p_exp_l6 < 0.05):
                verdict = "CONFIRMED_STEP4_AND_EXPECTANCY_TIER2"
            elif (s4_red_is > 0.3) and (s4_red_oos > 0.4) and (p_s4_l6 < 0.05):
                verdict = "CONFIRMED_STEP4_REDUCTION_EXP_INCONCLUSIVE"
            else:
                verdict = "REJECTED_INSUFFICIENT_EVIDENCE"

        val_rows.append({
            "FilterID": f["id"],
            "FilterName": f["name"],
            "EvidenceTier": f["tier"],
            "RetentionBand": f["band"],
            "Category": f["category"],
            "RuleDefinition": f["rule_desc"],
            # Full 2014-2026
            "Full_N": ev_full["N"],
            "Full_Retention_Pct": ev_full["Ret"],
            "Full_Step4Plus_Pct": ev_full["S4"],
            "Full_Step5_Pct": ev_full["S5"],
            "Full_Stops": ev_full["StCnt"],
            "Full_StopRate_Pct": ev_full["St"],
            "Full_NetPnL_USD": ev_full["Net"],
            "Full_ExpPerTrade_USD": ev_full["Exp"],
            "Full_PF": ev_full["PF"],
            "Full_CloseTime_MaxDD_USD": ev_full["CDD"],
            "Full_Overlap_FloatingDD_USD": ev_full["FDD"],
            "Full_R36B_MedVirtualDD_USD": ev_full["R36_Med"],
            "Full_R36B_WorstVirtualDD_USD": ev_full["R36_Worst"],
            "Full_R36B_Breach8k_Count": ev_full["R36_Breach10k"],
            # Strict IS (2014-2019)
            "IS_14_19_Ret_Pct": ev_is["Ret"],
            "IS_14_19_Step4Plus_Pct": ev_is["S4"],
            "IS_14_19_StopRate_Pct": ev_is["St"],
            "IS_14_19_ExpPerTrade_USD": ev_is["Exp"],
            "IS_14_19_NetPnL_USD": ev_is["Net"],
            # OOS (2020-2024)
            "OOS_20_24_Ret_Pct": ev_oos24["Ret"],
            "OOS_20_24_Step4Plus_Pct": ev_oos24["S4"],
            "OOS_20_24_StopRate_Pct": ev_oos24["St"],
            "OOS_20_24_NetPnL_USD": ev_oos24["Net"],
            # Parabolic Holdout (2025-2026)
            "Holdout_25_26_Ret_Pct": ev_hold["Ret"],
            "Holdout_25_26_Step4Plus_Pct": ev_hold["S4"],
            "Holdout_25_26_StopRate_Pct": ev_hold["St"],
            "Holdout_25_26_NetPnL_USD": ev_hold["Net"],
            # All OOS (2020-2026)
            "AllOOS_20_26_Step4Plus_Pct": ev_alloos["S4"],
            "AllOOS_20_26_Step5_Pct": ev_alloos["S5"],
            "AllOOS_20_26_StopRate_Pct": ev_alloos["St"],
            "AllOOS_20_26_ExpPerTrade_USD": ev_alloos["Exp"],
            "AllOOS_20_26_NetPnL_USD": ev_alloos["Net"],
            # Stationary Block Bootstrap (L=6 & L=12 months)
            "SB_L6_DeltaStep4_pp": round(float(b6["DeltaStep4Pct_Obs"]), 3) if b6 is not None else 0.0,
            "SB_L6_DeltaStep4_p": round(float(b6["DeltaStep4Pct_p_OneSided"]), 4) if b6 is not None else np.nan,
            "SB_L12_DeltaStep4_p": round(float(b12["DeltaStep4Pct_p_OneSided"]), 4) if b12 is not None else np.nan,
            "SB_L6_DeltaStop_pp": round(float(b6["DeltaStopPct_Obs"]), 3) if b6 is not None else 0.0,
            "SB_L6_DeltaStop_p": round(float(b6["DeltaStopPct_p_OneSided"]), 4) if b6 is not None else np.nan,
            "SB_L6_DeltaExpPerTrade_USD": round(float(b6["DeltaExpPerTrade_Obs"]), 3) if b6 is not None else 0.0,
            "SB_L6_DeltaExpPerTrade_CI05": round(float(b6["DeltaExpPerTrade_CI05"]), 3) if b6 is not None else np.nan,
            "SB_L6_DeltaExpPerTrade_CI95": round(float(b6["DeltaExpPerTrade_CI95"]), 3) if b6 is not None else np.nan,
            "SB_L6_DeltaExpPerTrade_p": round(float(b6["DeltaExpPerTrade_p_OneSided"]), 4) if b6 is not None else np.nan,
            "SB_L12_DeltaExpPerTrade_p": round(float(b12["DeltaExpPerTrade_p_OneSided"]), 4) if b12 is not None else np.nan,
            "SB_L6_DeltaNetPnL_USD": round(float(b6["DeltaNetPnL_Obs"]), 2) if b6 is not None else 0.0,
            "SB_L6_DeltaNetPnL_p": round(float(b6["DeltaNetPnL_p_OneSided"]), 4) if b6 is not None else np.nan,
            "StatisticalVerdict": verdict,
        })

    val_df = pd.DataFrame(val_rows)
    nb = val_df["FilterID"] != "F00_BASELINE"
    val_df["BH_q_Step4_L6"] = np.nan
    val_df["BH_q_ExpPerTrade_L6"] = np.nan
    val_df.loc[nb, "BH_q_Step4_L6"] = bh_fdr(val_df.loc[nb, "SB_L6_DeltaStep4_p"].values)
    val_df.loc[nb, "BH_q_ExpPerTrade_L6"] = bh_fdr(val_df.loc[nb, "SB_L6_DeltaExpPerTrade_p"].values)

    val_df.to_csv(deliv_dir / "FAM_Filter_Validation.csv", index=False)
    val_df.to_csv(out_dir / "09_filter_validation_master.csv", index=False)
    boot_df.to_csv(out_dir / "10_block_bootstrap_sensitivity_L1_to_L12.csv", index=False)
    wrc_df.to_csv(out_dir / "11_multiple_testing_wrc_spa.csv", index=False)

    wf_df, sens_df = _run_rolling_walk_forward_and_sensitivity(df)
    wf_df.to_csv(out_dir / "12_rolling_walk_forward_2019_2026.csv", index=False)
    sens_df.to_csv(out_dir / "13_parameter_perturbation_sensitivity.csv", index=False)

    t3_df = _run_tier3_adaptive_simulations(df, data_root, filters_map)
    t3_df.to_csv(out_dir / "14_tier3_hypothetical_adaptive_simulations.csv", index=False)

    r33_df = _audit_r33_concurrency(data_root)
    r33_df.to_csv(out_dir / "15_tier1_r33_concurrency_gate_audit.csv", index=False)

    return {"val": val_df, "boot": boot_df, "wrc": wrc_df, "wf": wf_df, "sens": sens_df, "t3": t3_df, "r33": r33_df}


if __name__ == "__main__":
    import sys
    sys.path.insert(0, str(pathlib.Path(__file__).parent))
    from r00_common_loader import build_or_load_master

    data_root = pathlib.Path("/tmp/fam_new_backtest/extracted/Files")
    cache_dir = pathlib.Path("/tmp/fam_final_research_build/cache")
    out_dir = pathlib.Path("/tmp/fam_final_research_build/results")
    deliv_dir = pathlib.Path("/tmp/fam_final_research_build/deliverables")

    df, _ = build_or_load_master(data_root, cache_dir)
    res = run_filters_adaptive_wf_stats(df, data_root, out_dir, deliv_dir)

    print("=== FILTER VALIDATION MASTER (EXACT REALIZED BANDS + $/TRADE EXPECTANCY) ===")
    cols = ["FilterID","RetentionBand","Full_Retention_Pct","Full_Step4Plus_Pct","Full_Step5_Pct","Full_StopRate_Pct",
            "Full_ExpPerTrade_USD","Full_NetPnL_USD","IS_14_19_Step4Plus_Pct","AllOOS_20_26_Step4Plus_Pct",
            "SB_L6_DeltaStep4_p","SB_L6_DeltaExpPerTrade_p","BH_q_Step4_L6","StatisticalVerdict"]
    print(res["val"][cols].to_string(index=False))

    print("\n=== MULTIPLE-TESTING CONTROL (WRC & HANSEN SPA) ===")
    print(res["wrc"].to_string(index=False))

    print("\n=== TIER 3 HYPOTHETICAL ADAPTIVE TRADE MANAGEMENT SIMULATIONS ===")
    print(res["t3"][["SimID","Retention_Pct","Est_Cross300_Stops_All","Est_Cross300_Rate_2025_2026_Pct",
                     "Scaled_ExpPerTrade_USD","Scaled_NetPnL_USD","Scaled_CloseTime_MaxDD_USD",
                     "Scaled_R36B_MedVirtualDD_USD","Scaled_R36B_WorstVirtualDD_USD","Scaled_R36B_Breach_8k_On_10kAcct"]].to_string(index=False))
