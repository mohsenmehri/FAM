#!/usr/bin/env python3
"""
FAM Phase 4.2 — Step 04: Comprehensive 9-Family Multi-Timeframe Feature & Gann Forensics
Covers ALL 9 required families across ALL 6 timeframes (M1, M5, M15, M30, H1, H4):
  1. RSI   (RSI, RSISlope5, Directional RSI, Extremeness)
  2. ADX   (ADX, ADXSlope5)
  3. DI    (DIPlus, DIMinus, DIGap, DI_Signed, DI_Aligned, DI_AgainstCount, DI_WithCount)
  4. EMA   (EMA200DistATR, EMA20/50/200Slope5ATR, EMAGap2050/50200ATR, EMACompressionATR,
            TrendAgainstCount, TrendWithCount, CounterEMA200, MTFEMA200Align)
  5. BB    (BB_Width_ATR, BB_Position, Directional BB_Position)
  6. CCI   (CCI, CCISlope5, Directional CCI, |CCI|)
  7. MACD  (MACD_Main/ATR, MACD_Signal/ATR, MACD_Hist/ATR, Directional MACD_Main & Hist)
  8. Stoch (Stoch_K, Stoch_D, Stoch_K-D, Directional Stoch_K & K-D)
  9. Gann  (SignedDistance1x1ATR, Directional Dist1x1, Above1x1 Aligned, PrimaryFanBullish Aligned,
            WaveBars, AnchorAgeBars, Multi-TF Gann Alignment Score 0..6)
  + Auxiliary Macro/Execution context (ATR, ATRDistance, SpreadToLadderD, WPR, ROC5/10, Session, BOS/CHoCH)
Includes:
  - Stop (105) vs TP (6,235) Cohen's d, Mann-Whitney U p-value, BH-FDR q-value, ROC-AUC
  - Top-Decile vs Bottom-Decile Stop Rate & Lift
  - Out-of-Sample Temporal Stability Audit: Train (2014-2019) vs OOS Test (2020-2026)
  - Step-Level Progression Audit across ALL 12,882 opened legs (Step 1..5 in PositionOpenDataset)
"""
from __future__ import annotations
import os
import pathlib
import numpy as np
import pandas as pd
from scipy import stats

REPO_ROOT = pathlib.Path(__file__).resolve().parents[3]
OUT_DIR = REPO_ROOT / "reports" / "phase_4_2_signal_quality" / "results"
OUT_DIR.mkdir(parents=True, exist_ok=True)
EXT_DIR = pathlib.Path(os.environ.get("FAM_P42_EXT_DIR", "/tmp/fam_p42_isolated/extracted"))
DATA = EXT_DIR / "data" / "Files"
TFS = ["M1", "M5", "M15", "M30", "H1", "H4"]


def cohens_d(a: np.ndarray, b: np.ndarray) -> float:
    a = a[np.isfinite(a)]
    b = b[np.isfinite(b)]
    if len(a) < 2 or len(b) < 2:
        return np.nan
    va, vb = np.var(a, ddof=1), np.var(b, ddof=1)
    pooled = np.sqrt(((len(a) - 1) * va + (len(b) - 1) * vb) / (len(a) + len(b) - 2))
    return float((np.mean(a) - np.mean(b)) / pooled) if pooled > 0 else 0.0


def roc_auc_fast(y_bin: np.ndarray, x: np.ndarray) -> float:
    mask = np.isfinite(x) & np.isfinite(y_bin)
    y = y_bin[mask]
    xv = x[mask]
    n1 = int(y.sum())
    n0 = len(y) - n1
    if n1 == 0 or n0 == 0:
        return np.nan
    ranks = stats.rankdata(xv)
    u = ranks[y == 1].sum() - n1 * (n1 + 1) / 2.0
    return float(u / (n1 * n0))


def decile_stop_rates(y_bin: np.ndarray, x: np.ndarray) -> tuple[float, float, float]:
    mask = np.isfinite(x) & np.isfinite(y_bin)
    y = y_bin[mask]
    xv = x[mask]
    if len(xv) < 50 or np.nanstd(xv) == 0:
        return np.nan, np.nan, np.nan
    q10, q90 = np.nanpercentile(xv, [10, 90])
    lo = y[xv <= q10]
    hi = y[xv >= q90]
    r_lo = 100.0 * float(lo.mean()) if len(lo) else np.nan
    r_hi = 100.0 * float(hi.mean()) if len(hi) else np.nan
    base = 100.0 * float(y.mean())
    max_lift = max(r_lo, r_hi) / base if (base > 0 and np.isfinite(r_lo) and np.isfinite(r_hi)) else np.nan
    return r_lo, r_hi, max_lift


def bh_fdr(pvals: np.ndarray) -> np.ndarray:
    p = np.where(np.isfinite(pvals), pvals, 1.0)
    order = np.argsort(p)
    m = len(p)
    q = np.empty(m)
    prev = 1.0
    for rank_rev, idx in enumerate(order[::-1]):
        rank = m - rank_rev
        val = min(prev, p[idx] * m / rank)
        q[idx] = val
        prev = val
    return q


def build_gann_wide(rx: pd.DataFrame) -> pd.DataFrame:
    g = pd.read_csv(DATA / "FAM_MT5Research_TESTER_123456_XAUUSD_1388708522_61805703_GannSignal.csv", sep=";", low_memory=False)
    if len(g.columns) == 1:
        g = pd.read_csv(DATA / "FAM_MT5Research_TESTER_123456_XAUUSD_1388708522_61805703_GannSignal.csv", sep=",", low_memory=False)
    g["key"] = g["Side"].astype(str) + "|" + g["SignalTime"].astype(str)
    rx_keys = set(rx["Direction"].astype(str) + "|" + rx["SignalTime"].astype(str))
    g = g[g["key"].isin(rx_keys)].copy()
    # Pivot 6 TFs to wide
    wide_parts = []
    for tf in TFS:
        sub = g[g["Timeframe"] == tf].drop_duplicates(subset=["key"]).set_index("key")
        cols = {}
        for c in ["Valid", "SignedDistance1x1ATR", "Above1x1", "PrimaryFanBullish", "WaveBars", "AnchorAgeBars", "SlopePricePerBar", "Zone"]:
            cols[f"Gann_{tf}_{c}"] = sub[c]
        wide_parts.append(pd.DataFrame(cols))
    gw = pd.concat(wide_parts, axis=1).reset_index()
    return gw


def main() -> None:
    rx_f = pd.read_csv(DATA / "RX_XAUUSD_RX_1388707200_XAUUSD_Features.csv", low_memory=False)
    rx_l = pd.read_csv(DATA / "RX_XAUUSD_RX_1388707200_XAUUSD_Labels.csv", low_memory=False)
    rx = rx_f.merge(rx_l, on="SetupID", suffixes=("", "_lbl"), validate="one_to_one")
    rx["key"] = rx["Direction"].astype(str) + "|" + rx["SignalTime"].astype(str)
    gw = build_gann_wide(rx)
    rx = rx.merge(gw, on="key", how="left", validate="one_to_one")

    closed = rx[rx["FinalEvent"].isin(["STOP", "TP"])].copy()
    closed["is_stop"] = (closed["FinalEvent"] == "STOP").astype(int)
    closed["is_s4p"] = (closed["MaxStep"] >= 4).astype(int)
    closed["Year"] = pd.to_datetime(closed["SignalTime"], format="%Y.%m.%d %H:%M:%S").dt.year
    sgn = np.where(closed["Direction"] == "BUY", 1.0, -1.0)
    is_buy = (closed["Direction"] == "BUY").to_numpy()

    # Construct clean directional & normalized features for all 9 families x 6 TFs!
    feat_defs = []  # (col_name, family, tf, kind, desc)
    new_cols = {}

    for tf in TFS:
        atr = pd.to_numeric(closed[f"{tf}_ATR"], errors="coerce").replace(0, np.nan)
        # 1. RSI
        rsi = pd.to_numeric(closed[f"{tf}_RSI"], errors="coerce")
        new_cols[f"{tf}_Dir_RSI"] = sgn * (rsi - 50.0)
        new_cols[f"{tf}_Abs_RSI50"] = np.abs(rsi - 50.0)
        new_cols[f"{tf}_Dir_RSISlope5"] = sgn * pd.to_numeric(closed[f"{tf}_RSISlope5"], errors="coerce")
        feat_defs += [
            (f"{tf}_Dir_RSI", "RSI", tf, "Directional", f"{tf} RSI With-Trade (sgn*(RSI-50))"),
            (f"{tf}_Abs_RSI50", "RSI", tf, "Magnitude", f"{tf} |RSI - 50| Extremeness"),
            (f"{tf}_Dir_RSISlope5", "RSI", tf, "Directional", f"{tf} RSI 5-bar Slope With-Trade"),
        ]
        # 2. ADX
        feat_defs += [
            (f"{tf}_ADX", "ADX", tf, "Magnitude", f"{tf} ADX(14)"),
            (f"{tf}_ADXSlope5", "ADX", tf, "Slope", f"{tf} ADX 5-bar Slope"),
        ]
        # 3. DI
        new_cols[f"{tf}_Abs_DIGap"] = np.abs(pd.to_numeric(closed[f"{tf}_DIGap"], errors="coerce"))
        feat_defs += [
            (f"{tf}_DI_Signed", "DI", tf, "Directional", f"{tf} DI Signed With-Trade (+DI/-DI)"),
            (f"{tf}_DI_Aligned", "DI", tf, "Directional", f"{tf} DI Aligned Binary (0/1)"),
            (f"{tf}_Abs_DIGap", "DI", tf, "Magnitude", f"{tf} |+DI - -DI| Gap"),
        ]
        # 4. EMA
        new_cols[f"{tf}_Dir_EMA200DistATR"] = sgn * pd.to_numeric(closed[f"{tf}_EMA200DistATR"], errors="coerce")
        new_cols[f"{tf}_Abs_EMA200DistATR"] = np.abs(pd.to_numeric(closed[f"{tf}_EMA200DistATR"], errors="coerce"))
        new_cols[f"{tf}_Dir_EMA20Slope5ATR"] = sgn * pd.to_numeric(closed[f"{tf}_EMA20Slope5ATR"], errors="coerce")
        new_cols[f"{tf}_Dir_EMA50Slope5ATR"] = sgn * pd.to_numeric(closed[f"{tf}_EMA50Slope5ATR"], errors="coerce")
        new_cols[f"{tf}_Dir_EMA200Slope5ATR"] = sgn * pd.to_numeric(closed[f"{tf}_EMA200Slope5ATR"], errors="coerce")
        new_cols[f"{tf}_Dir_EMAGap2050ATR"] = sgn * pd.to_numeric(closed[f"{tf}_EMAGap2050ATR"], errors="coerce")
        new_cols[f"{tf}_Dir_EMAGap50200ATR"] = sgn * pd.to_numeric(closed[f"{tf}_EMAGap50200ATR"], errors="coerce")
        feat_defs += [
            (f"{tf}_Dir_EMA200DistATR", "EMA", tf, "Directional", f"{tf} Price-EMA200 / ATR With-Trade"),
            (f"{tf}_Abs_EMA200DistATR", "EMA", tf, "Magnitude", f"{tf} |Price-EMA200| / ATR"),
            (f"{tf}_Dir_EMA20Slope5ATR", "EMA", tf, "Directional", f"{tf} EMA20 Slope5 / ATR With-Trade"),
            (f"{tf}_Dir_EMA50Slope5ATR", "EMA", tf, "Directional", f"{tf} EMA50 Slope5 / ATR With-Trade"),
            (f"{tf}_Dir_EMA200Slope5ATR", "EMA", tf, "Directional", f"{tf} EMA200 Slope5 / ATR With-Trade"),
            (f"{tf}_Dir_EMAGap2050ATR", "EMA", tf, "Directional", f"{tf} (EMA20-EMA50)/ATR With-Trade"),
            (f"{tf}_Dir_EMAGap50200ATR", "EMA", tf, "Directional", f"{tf} (EMA50-EMA200)/ATR With-Trade"),
            (f"{tf}_EMACompressionATR", "EMA", tf, "Magnitude", f"{tf} EMA Compression / ATR"),
        ]
        # 5. BB
        bbp = pd.to_numeric(closed[f"{tf}_BB_Position"], errors="coerce")
        new_cols[f"{tf}_Dir_BB_Position"] = sgn * (bbp - 0.5)
        feat_defs += [
            (f"{tf}_BB_Width_ATR", "BB", tf, "Magnitude", f"{tf} Bollinger Band Width / ATR"),
            (f"{tf}_Dir_BB_Position", "BB", tf, "Directional", f"{tf} BB Position With-Trade (sgn*(pos-0.5))"),
        ]
        # 6. CCI
        cci = pd.to_numeric(closed[f"{tf}_CCI"], errors="coerce")
        new_cols[f"{tf}_Dir_CCI"] = sgn * cci
        new_cols[f"{tf}_Abs_CCI"] = np.abs(cci)
        new_cols[f"{tf}_Dir_CCISlope5"] = sgn * pd.to_numeric(closed[f"{tf}_CCISlope5"], errors="coerce")
        feat_defs += [
            (f"{tf}_Dir_CCI", "CCI", tf, "Directional", f"{tf} CCI With-Trade (sgn*CCI)"),
            (f"{tf}_Abs_CCI", "CCI", tf, "Magnitude", f"{tf} |CCI| Extremeness"),
            (f"{tf}_Dir_CCISlope5", "CCI", tf, "Directional", f"{tf} CCI 5-bar Slope With-Trade"),
        ]
        # 7. MACD (ATR-normalized so gold $1200 in 2014 and $5000 in 2026 are 100% scale-invariant!)
        mm = pd.to_numeric(closed[f"{tf}_MACD_Main"], errors="coerce") / atr
        ms = pd.to_numeric(closed[f"{tf}_MACD_Signal"], errors="coerce") / atr
        mh = pd.to_numeric(closed[f"{tf}_MACD_Hist"], errors="coerce") / atr
        new_cols[f"{tf}_Dir_MACD_Main_ATR"] = sgn * mm
        new_cols[f"{tf}_Dir_MACD_Signal_ATR"] = sgn * ms
        new_cols[f"{tf}_Dir_MACD_Hist_ATR"] = sgn * mh
        new_cols[f"{tf}_Abs_MACD_Main_ATR"] = np.abs(mm)
        feat_defs += [
            (f"{tf}_Dir_MACD_Main_ATR", "MACD", tf, "Directional", f"{tf} MACD Main / ATR With-Trade"),
            (f"{tf}_Dir_MACD_Signal_ATR", "MACD", tf, "Directional", f"{tf} MACD Signal / ATR With-Trade"),
            (f"{tf}_Dir_MACD_Hist_ATR", "MACD", tf, "Directional", f"{tf} MACD Hist / ATR With-Trade"),
            (f"{tf}_Abs_MACD_Main_ATR", "MACD", tf, "Magnitude", f"{tf} |MACD Main| / ATR"),
        ]
        # 8. Stochastic
        sk = pd.to_numeric(closed[f"{tf}_Stoch_K"], errors="coerce")
        sd_val = pd.to_numeric(closed[f"{tf}_Stoch_D"], errors="coerce")
        new_cols[f"{tf}_Dir_Stoch_K"] = sgn * (sk - 50.0)
        new_cols[f"{tf}_Dir_Stoch_D"] = sgn * (sd_val - 50.0)
        new_cols[f"{tf}_Dir_Stoch_KD_Diff"] = sgn * (sk - sd_val)
        feat_defs += [
            (f"{tf}_Dir_Stoch_K", "Stochastic", tf, "Directional", f"{tf} Stoch %K With-Trade (sgn*(K-50))"),
            (f"{tf}_Dir_Stoch_D", "Stochastic", tf, "Directional", f"{tf} Stoch %D With-Trade (sgn*(D-50))"),
            (f"{tf}_Dir_Stoch_KD_Diff", "Stochastic", tf, "Directional", f"{tf} Stoch (%K-%D) With-Trade"),
        ]
        # 9. Gann
        gd = pd.to_numeric(closed[f"Gann_{tf}_SignedDistance1x1ATR"], errors="coerce")
        ga = pd.to_numeric(closed[f"Gann_{tf}_Above1x1"], errors="coerce")
        gf = pd.to_numeric(closed[f"Gann_{tf}_PrimaryFanBullish"], errors="coerce")
        gw_bars = pd.to_numeric(closed[f"Gann_{tf}_WaveBars"], errors="coerce")
        new_cols[f"Gann_{tf}_Dir_Dist1x1ATR"] = sgn * gd
        new_cols[f"Gann_{tf}_Abs_Dist1x1ATR"] = np.abs(gd)
        new_cols[f"Gann_{tf}_Above1x1_Aligned"] = np.where(ga.isna(), np.nan, np.where(is_buy, ga == 1, ga == 0).astype(float))
        new_cols[f"Gann_{tf}_FanDir_Aligned"] = np.where(gf.isna(), np.nan, np.where(is_buy, gf == 1, gf == 0).astype(float))
        new_cols[f"Gann_{tf}_WaveBars_Num"] = gw_bars
        feat_defs += [
            (f"Gann_{tf}_Dir_Dist1x1ATR", "Gann", tf, "Directional", f"{tf} Gann Signed Dist to 1x1 / ATR With-Trade"),
            (f"Gann_{tf}_Abs_Dist1x1ATR", "Gann", tf, "Magnitude", f"{tf} Gann |Dist to 1x1| / ATR"),
            (f"Gann_{tf}_Above1x1_Aligned", "Gann", tf, "Directional", f"{tf} Gann Above1x1 Aligned with Trade (0/1)"),
            (f"Gann_{tf}_FanDir_Aligned", "Gann", tf, "Directional", f"{tf} Gann Primary Fan Direction Aligned (0/1)"),
            (f"Gann_{tf}_WaveBars_Num", "Gann", tf, "Magnitude", f"{tf} Gann Wave Length (bars)"),
        ]
        # Auxiliary Volatility/Momentum (ATR, WPR, ROC)
        new_cols[f"{tf}_ATR_Pct"] = atr / pd.to_numeric(closed["FillPrice"], errors="coerce").replace(0, np.nan) * 100.0
        new_cols[f"{tf}_Dir_ROC5_ATR"] = sgn * pd.to_numeric(closed[f"{tf}_ROC5_ATR"], errors="coerce")
        feat_defs += [
            (f"{tf}_ATR", "Volatility_Aux", tf, "Magnitude", f"{tf} ATR (raw USD)"),
            (f"{tf}_ATR_Pct", "Volatility_Aux", tf, "Magnitude", f"{tf} ATR % of Price (scale-invariant)"),
            (f"{tf}_Dir_ROC5_ATR", "Volatility_Aux", tf, "Directional", f"{tf} ROC5 / ATR With-Trade"),
        ]

    # Cross-TF composite scores
    new_cols["Gann_FanAligned_Count_6TF"] = sum(new_cols[f"Gann_{tf}_FanDir_Aligned"] for tf in TFS)
    new_cols["Gann_Above1x1_Aligned_Count_6TF"] = sum(new_cols[f"Gann_{tf}_Above1x1_Aligned"] for tf in TFS)
    new_cols["Gann_Mean_Dir_Dist1x1ATR"] = np.nanmean(np.vstack([new_cols[f"Gann_{tf}_Dir_Dist1x1ATR"] for tf in TFS]), axis=0)
    new_cols["ATRDistance_Pct"] = pd.to_numeric(closed["ATRDistance"], errors="coerce") / pd.to_numeric(closed["FillPrice"], errors="coerce") * 100.0
    feat_defs += [
        ("TrendAgainstCount", "EMA", "MTF", "Composite", "MTF EMA TrendAgainstCount (0..6)"),
        ("TrendWithCount", "EMA", "MTF", "Composite", "MTF EMA TrendWithCount (0..6)"),
        ("CounterEMA200", "EMA", "MTF", "Composite", "CounterEMA200 flag (0/1)"),
        ("MTFEMA200Align", "EMA", "MTF", "Composite", "MTF EMA200 Alignment Count"),
        ("DI_AgainstCount", "DI", "MTF", "Composite", "MTF DI_AgainstCount (0..6)"),
        ("DI_WithCount", "DI", "MTF", "Composite", "MTF DI_WithCount (0..6)"),
        ("MTFDIAlign", "DI", "MTF", "Composite", "MTF DI Alignment Count"),
        ("Gann_FanAligned_Count_6TF", "Gann", "MTF", "Composite", "Gann Fan Direction Aligned Count (0..6)"),
        ("Gann_Above1x1_Aligned_Count_6TF", "Gann", "MTF", "Composite", "Gann Above1x1 Aligned Count (0..6)"),
        ("Gann_Mean_Dir_Dist1x1ATR", "Gann", "MTF", "Composite", "Gann Mean Directional Dist to 1x1 / ATR"),
        ("ATRDistance", "Volatility_Aux", "MTF", "Composite", "Ladder ATR(14)*2.5 Distance D (USD)"),
        ("ATRDistance_Pct", "Volatility_Aux", "MTF", "Composite", "Ladder D as % of Gold Price"),
        ("SpreadToLadderD", "Volatility_Aux", "MTF", "Composite", "Spread / Ladder D Ratio"),
        ("SpreadEntry", "Volatility_Aux", "M1", "Composite", "Entry Spread (points)"),
        ("CandleATRNorm", "Volatility_Aux", "M1", "Composite", "Signal Candle Range / ATR"),
        ("BreakOfStructureFlag", "Structure_Aux", "MTF", "Composite", "Break of Structure Flag"),
        ("ChangeOfCharacterFlag", "Structure_Aux", "MTF", "Composite", "Change of Character Flag"),
    ]

    closed = pd.concat([closed, pd.DataFrame(new_cols, index=closed.index)], axis=1)

    # Save enriched closed setups table to /tmp for Script 05 reuse (keeps git clean & fast)
    closed.to_pickle("/tmp/fam_p42_isolated/enriched_closed_setups.pkl")

    # Compute full univariate stats + Train (2014-2019) vs OOS (2020-2026) stability
    y_all = closed["is_stop"].to_numpy(dtype=float)
    y_s4 = closed["is_s4p"].to_numpy(dtype=float)
    m_tr = (closed["Year"] <= 2019).to_numpy()
    m_te = (closed["Year"] >= 2020).to_numpy()

    stat_rows = []
    oos_rows = []
    for col, fam, tf, kind, desc in feat_defs:
        xv = pd.to_numeric(closed[col], errors="coerce").to_numpy(dtype=float)
        sv = xv[(y_all == 1) & np.isfinite(xv)]
        tv = xv[(y_all == 0) & np.isfinite(xv)]
        if len(sv) < 5 or len(tv) < 5:
            continue
        mw_p = float(stats.mannwhitneyu(sv, tv, alternative="two-sided")[1]) if (np.std(sv) > 0 or np.std(tv) > 0) else 1.0
        d_all = cohens_d(sv, tv)
        auc_stop = roc_auc_fast(y_all, xv)
        auc_s4 = roc_auc_fast(y_s4, xv)
        auc_abs = max(auc_stop, 1.0 - auc_stop) if np.isfinite(auc_stop) else np.nan
        r_lo, r_hi, lift = decile_stop_rates(y_all, xv)

        # Train vs Test OOS
        d_tr = cohens_d(xv[m_tr & (y_all == 1)], xv[m_tr & (y_all == 0)])
        d_te = cohens_d(xv[m_te & (y_all == 1)], xv[m_te & (y_all == 0)])
        auc_tr = roc_auc_fast(y_all[m_tr], xv[m_tr])
        auc_te = roc_auc_fast(y_all[m_te], xv[m_te])
        same_sign = bool(np.isfinite(d_tr) and np.isfinite(d_te) and (np.sign(d_tr) == np.sign(d_te)) and abs(d_tr) > 0.05 and abs(d_te) > 0.05)

        stat_rows.append({
            "Feature": col,
            "Family": fam,
            "Timeframe": tf,
            "FeatureKind": kind,
            "Description": desc,
            "N_Stop": len(sv),
            "N_TP": len(tv),
            "Stop_Mean": round(float(np.mean(sv)), 6),
            "Stop_Median": round(float(np.median(sv)), 6),
            "TP_Mean": round(float(np.mean(tv)), 6),
            "TP_Median": round(float(np.median(tv)), 6),
            "Cohens_d": round(d_all, 4),
            "ROC_AUC_Stop": round(auc_stop, 4),
            "ROC_AUC_Abs": round(auc_abs, 4),
            "ROC_AUC_Step4Plus": round(auc_s4, 4),
            "Decile1_StopRate_Pct": round(r_lo, 3) if np.isfinite(r_lo) else np.nan,
            "Decile10_StopRate_Pct": round(r_hi, 3) if np.isfinite(r_hi) else np.nan,
            "MaxDecileLift": round(lift, 3) if np.isfinite(lift) else np.nan,
            "MW_p_value": mw_p,
            "Train_2014_2019_d": round(d_tr, 4) if np.isfinite(d_tr) else np.nan,
            "OOS_2020_2026_d": round(d_te, 4) if np.isfinite(d_te) else np.nan,
            "Train_AUC": round(auc_tr, 4) if np.isfinite(auc_tr) else np.nan,
            "OOS_AUC": round(auc_te, 4) if np.isfinite(auc_te) else np.nan,
            "OOS_SameSign": same_sign,
        })

    st_df = pd.DataFrame(stat_rows)
    st_df["FDR_q_value"] = np.round(bh_fdr(st_df["MW_p_value"].to_numpy()), 6)
    st_df["FDR_Significant_005"] = st_df["FDR_q_value"] < 0.05
    st_df = st_df.sort_values("ROC_AUC_Abs", ascending=False).reset_index(drop=True)
    st_df.to_csv(OUT_DIR / "04_all_9_families_mtf_feature_stats.csv", index=False)

    # Family ranking summary
    fam_rows = []
    for fam, grp in st_df.groupby("Family"):
        top = grp.iloc[0]
        fam_rows.append({
            "Family": fam,
            "N_Features_Tested": len(grp),
            "N_FDR_Sig_005": int(grp["FDR_Significant_005"].sum()),
            "N_OOS_SameSign_FDR005": int((grp["FDR_Significant_005"] & grp["OOS_SameSign"]).sum()),
            "Best_Feature": top["Feature"],
            "Best_TF": top["Timeframe"],
            "Best_ROC_AUC_Abs": top["ROC_AUC_Abs"],
            "Best_Cohens_d": top["Cohens_d"],
            "Best_FDR_q": top["FDR_q_value"],
            "Best_Train_AUC": top["Train_AUC"],
            "Best_OOS_AUC": top["OOS_AUC"],
            "Best_OOS_SameSign": top["OOS_SameSign"],
        })
    fam_df = pd.DataFrame(fam_rows).sort_values("Best_ROC_AUC_Abs", ascending=False).reset_index(drop=True)
    fam_df.to_csv(OUT_DIR / "04_family_summary_ranking.csv", index=False)

    # Dedicated Gann MTF & Zone breakdown CSV
    gann_rows = []
    for tf in TFS:
        for col, label in [
            (f"Gann_{tf}_FanDir_Aligned", "PrimaryFanDir_Aligned"),
            (f"Gann_{tf}_Above1x1_Aligned", "Above1x1_Aligned"),
        ]:
            for val in [0.0, 1.0]:
                g = closed[closed[col] == val]
                if len(g) == 0:
                    continue
                gann_rows.append({
                    "Timeframe": tf,
                    "Dimension": label,
                    "Aligned": int(val),
                    "N_Setups": len(g),
                    "N_Stops": int(g["is_stop"].sum()),
                    "StopRate_Pct": round(100.0 * g["is_stop"].mean(), 3),
                    "Step4PlusRate_Pct": round(100.0 * g["is_s4p"].mean(), 3),
                    "NetProfit_USD": round(float(g["FinalProfit"].sum()), 2),
                    "Expectancy_USD": round(float(g["FinalProfit"].mean()), 3),
                })
    for cnt, g in closed.groupby("Gann_FanAligned_Count_6TF"):
        gann_rows.append({
            "Timeframe": "ALL_6TF",
            "Dimension": "Gann_FanAligned_Count_6TF",
            "Aligned": int(cnt),
            "N_Setups": len(g),
            "N_Stops": int(g["is_stop"].sum()),
            "StopRate_Pct": round(100.0 * g["is_stop"].mean(), 3),
            "Step4PlusRate_Pct": round(100.0 * g["is_s4p"].mean(), 3),
            "NetProfit_USD": round(float(g["FinalProfit"].sum()), 2),
            "Expectancy_USD": round(float(g["FinalProfit"].mean()), 3),
        })
    pd.DataFrame(gann_rows).to_csv(OUT_DIR / "04_gann_mtf_stop_vs_tp.csv", index=False)

    # Top OOS stability table
    oos_df = st_df[st_df["FDR_Significant_005"]].sort_values("ROC_AUC_Abs", ascending=False).head(40)
    oos_df.to_csv(OUT_DIR / "04_oos_stability_2014_2019_vs_2020_2026.csv", index=False)

    # Step progression across ALL 12,882 opened legs in PositionOpenDataset
    pos = pd.read_csv(DATA / "PositionOpenDataset_XAUUSD.csv", skiprows=1, low_memory=False)
    step_rows = []
    for stp, grp in pos.groupby("StepNo"):
        ns = int((grp["SetupFinalEvent"] == "STOP").sum())
        nt = int((grp["SetupFinalEvent"] == "TP").sum())
        n_tot = len(grp)
        rec = {
            "StepNo": int(stp),
            "TotalLegs": n_tot,
            "StopSetupLegs": ns,
            "TPSetupLegs": nt,
            "OtherLegs": n_tot - ns - nt,
            "ConditionalStopRate_Pct": round(100.0 * ns / n_tot, 3),
            "Mean_BaseATRDistance": round(float(pd.to_numeric(grp["BaseATRDistance"], errors="coerce").mean()), 4),
            "Stop_Mean_BaseATRDistance": round(float(pd.to_numeric(grp.loc[grp["SetupFinalEvent"]=="STOP", "BaseATRDistance"], errors="coerce").mean()), 4),
            "TP_Mean_BaseATRDistance": round(float(pd.to_numeric(grp.loc[grp["SetupFinalEvent"]=="TP", "BaseATRDistance"], errors="coerce").mean()), 4),
            "Mean_AdverseFillVsPlannedATR": round(float(pd.to_numeric(grp["AdverseFillVsPlannedATR"], errors="coerce").mean()), 4),
            "Stop_Mean_AdverseFillATR": round(float(pd.to_numeric(grp.loc[grp["SetupFinalEvent"]=="STOP", "AdverseFillVsPlannedATR"], errors="coerce").mean()), 4),
            "TP_Mean_AdverseFillATR": round(float(pd.to_numeric(grp.loc[grp["SetupFinalEvent"]=="TP", "AdverseFillVsPlannedATR"], errors="coerce").mean()), 4),
        }
        step_rows.append(rec)
    pd.DataFrame(step_rows).to_csv(OUT_DIR / "04_step_progression_12882_positions.csv", index=False)

    print(f"[04] Tested {len(st_df)} features across all 9 indicator families + auxiliary | FDR<0.05 count = {int(st_df['FDR_Significant_005'].sum())}")
    print("\n=== 9-FAMILY SUMMARY RANKING ===")
    print(fam_df.to_string(index=False))
    print("\n=== TOP 15 OVERALL SIGNAL-QUALITY PREDICTORS (STOP vs TP) ===")
    print(st_df[["Feature", "Family", "Timeframe", "Cohens_d", "ROC_AUC_Stop", "FDR_q_value", "Train_AUC", "OOS_AUC", "OOS_SameSign"]].head(15).to_string(index=False))


if __name__ == "__main__":
    main()
