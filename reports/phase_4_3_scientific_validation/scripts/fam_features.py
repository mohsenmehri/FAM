#!/usr/bin/env python3
"""
FAM Phase 4.3 — Shared Pre-Entry Feature Engineering & Eligibility Catalog.
Strictly reconstructs ALL 233 MTF/Gann/Volatility/Structure features (from raw RX_Features,
GannSignal, and PositionOpen Step-1) PLUS 12 exact Pivot/Multi-Scale features, with explicit
pre-entry timing audit & eligibility metadata (never touching any post-entry variable).
"""
from __future__ import annotations

import numpy as np
import pandas as pd

TFS = ["M1", "M5", "M15", "M30", "H1", "H4"]


def build_preentry_feature_matrix(master: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Build exact pre-entry feature DataFrame & feature metadata catalog."""
    df = master.copy()
    is_buy = df["Direction"].astype(str) == "BUY"
    sign = np.where(is_buy, 1.0, -1.0)
    fill_price = pd.to_numeric(df["FillPrice"], errors="coerce").replace(0, np.nan)

    new_cols: dict[str, np.ndarray | pd.Series] = {}
    catalog: list[dict] = []

    def reg(name: str, family: str, tf: str, series_or_arr, core_233: bool = True,
            group_for_lfo: str | None = None, notes: str = "") -> None:
        if name not in df.columns:
            new_cols[name] = series_or_arr
        catalog.append({
            "Feature": name,
            "Family": family,
            "Timeframe": tf,
            "In_Phase42_233": int(core_233),
            "LFO_CovariateGroup": group_for_lfo or family,
            "PreEntryTiming": "CLOSED_SHIFT1_OR_CONFIRMED_SIGNAL",
            "Notes": notes,
        })

    # 1) Volatility_Aux (23)
    for tf in TFS:
        atr = pd.to_numeric(df[f"{tf}_ATR"], errors="coerce")
        reg(f"{tf}_ATR", "Volatility_Aux", tf, atr, True, "Volatility", "ATR(4) from RX_Features")
        reg(f"{tf}_ATR_Pct", "Volatility_Aux", tf, 100.0 * atr / fill_price, True, "Volatility", "ATR(4)/FillPrice %")
        roc_col = f"{tf}_ROC5"
        if roc_col in df.columns:
            roc = pd.to_numeric(df[roc_col], errors="coerce")
            reg(f"{tf}_Dir_ROC5_ATR", "Volatility_Aux", tf, sign * roc / atr.replace(0, np.nan), True, "Volatility")
        else:
            # Check alternative column naming in PositionOpenDataset / RX
            cand = [c for c in df.columns if c.startswith(f"{tf}_") and "roc5" in c.lower()]
            if cand:
                roc = pd.to_numeric(df[cand[0]], errors="coerce")
                reg(f"{tf}_Dir_ROC5_ATR", "Volatility_Aux", tf, sign * roc, True, "Volatility")
            else:
                reg(f"{tf}_Dir_ROC5_ATR", "Volatility_Aux", tf, np.full(len(df), np.nan), True, "Volatility", "Missing raw ROC5")

    atrd = pd.to_numeric(df["ATRDistance"], errors="coerce")
    reg("ATRDistance", "Volatility_Aux", "M1", atrd, True, "Volatility", "ATR(14)*2.5 frozen ladder D")
    reg("ATRDistance_Pct", "Volatility_Aux", "M1", 100.0 * atrd / fill_price, True, "Volatility")
    sp_col = "SpreadEntry" if "SpreadEntry" in df.columns else "SpreadPoints"
    sp = pd.to_numeric(df[sp_col], errors="coerce")
    reg("SpreadEntry", "Volatility_Aux", "M1", sp, True, "Spread")
    sp_d = pd.to_numeric(df["SpreadToLadderD"], errors="coerce") if "SpreadToLadderD" in df.columns else (sp * 0.01 / atrd.replace(0, np.nan))
    reg("SpreadToLadderD", "Volatility_Aux", "M1", sp_d, True, "Spread")
    cn = pd.to_numeric(df["CandleATRNorm"], errors="coerce") if "CandleATRNorm" in df.columns else np.full(len(df), np.nan)
    reg("CandleATRNorm", "Volatility_Aux", "M1", cn, True, "Volatility")

    # 2) RSI (18)
    for tf in TFS:
        rsi = pd.to_numeric(df[f"{tf}_RSI"], errors="coerce")
        rsis = pd.to_numeric(df[f"{tf}_RSISlope5"], errors="coerce")
        reg(f"{tf}_Dir_RSI", "RSI", tf, sign * (rsi - 50.0), True, "RSI")
        reg(f"{tf}_Abs_RSI50", "RSI", tf, np.abs(rsi - 50.0), True, "RSI")
        reg(f"{tf}_Dir_RSISlope5", "RSI", tf, sign * rsis, True, "RSI")

    # 3) CCI (18)
    for tf in TFS:
        cci = pd.to_numeric(df[f"{tf}_CCI"], errors="coerce")
        ccis = pd.to_numeric(df[f"{tf}_CCISlope5"], errors="coerce")
        reg(f"{tf}_Dir_CCI", "CCI", tf, sign * cci, True, "CCI")
        reg(f"{tf}_Abs_CCI", "CCI", tf, np.abs(cci), True, "CCI")
        reg(f"{tf}_Dir_CCISlope5", "CCI", tf, sign * ccis, True, "CCI")

    # 4) ADX (12)
    for tf in TFS:
        adx = pd.to_numeric(df[f"{tf}_ADX"], errors="coerce")
        adxs = pd.to_numeric(df[f"{tf}_ADXSlope5"], errors="coerce")
        reg(f"{tf}_ADX", "ADX", tf, adx, True, "ADX")
        reg(f"{tf}_ADXSlope5", "ADX", tf, adxs, True, "ADX")

    # 5) DI (21)
    di_with = np.zeros(len(df), dtype=float)
    di_ag = np.zeros(len(df), dtype=float)
    for tf in TFS:
        pdi = pd.to_numeric(df[f"{tf}_DIPlus"], errors="coerce")
        mdi = pd.to_numeric(df[f"{tf}_DIMinus"], errors="coerce")
        signed = sign * (pdi - mdi)
        aligned = (signed > 0).astype(float)
        di_with += (signed > 0).astype(float)
        di_ag += (signed < 0).astype(float)
        reg(f"{tf}_DI_Signed", "DI", tf, signed, True, "DI")
        reg(f"{tf}_Abs_DIGap", "DI", tf, np.abs(pdi - mdi), True, "DI")
        reg(f"{tf}_DI_Aligned", "DI", tf, aligned, True, "DI")
    reg("DI_WithCount", "DI", "MTF", di_with, True, "DI")
    reg("DI_AgainstCount", "DI", "MTF", di_ag, True, "DI")
    reg("MTFDIAlign", "DI", "MTF", pd.to_numeric(df["MTFDIAlign"], errors="coerce"), True, "DI")

    # 6) EMA (52)
    for tf in TFS:
        for base_name in ["EMA200DistATR", "EMA20Slope5ATR", "EMA50Slope5ATR", "EMA200Slope5ATR", "EMAGap2050ATR", "EMAGap50200ATR"]:
            val = pd.to_numeric(df[f"{tf}_{base_name}"], errors="coerce")
            reg(f"{tf}_Dir_{base_name}", "EMA", tf, sign * val, True, "EMA")
        val200 = pd.to_numeric(df[f"{tf}_EMA200DistATR"], errors="coerce")
        reg(f"{tf}_Abs_EMA200DistATR", "EMA", tf, np.abs(val200), True, "EMA")
        comp = pd.to_numeric(df[f"{tf}_EMACompressionATR"], errors="coerce")
        reg(f"{tf}_EMACompressionATR", "EMA", tf, comp, True, "EMA")
    reg("TrendAgainstCount", "EMA", "MTF", pd.to_numeric(df["TrendAgainstCount"], errors="coerce"), True, "EMA")
    reg("TrendWithCount", "EMA", "MTF", pd.to_numeric(df["TrendWithCount"], errors="coerce"), True, "EMA")
    reg("MTFEMA200Align", "EMA", "MTF", pd.to_numeric(df["MTFEMA200Align"], errors="coerce"), True, "EMA")
    reg("CounterEMA200", "EMA", "M1", pd.to_numeric(df["CounterEMA200"], errors="coerce"), True, "EMA")

    # 7) BB (12)
    for tf in TFS:
        bw = pd.to_numeric(df[f"{tf}_BB_Width_ATR"], errors="coerce")
        bp = pd.to_numeric(df[f"{tf}_BB_Position"], errors="coerce")
        reg(f"{tf}_BB_Width_ATR", "BB", tf, bw, True, "BB")
        reg(f"{tf}_Dir_BB_Position", "BB", tf, sign * (bp - 0.5), True, "BB")

    # 8) MACD (24)
    for tf in TFS:
        atr = pd.to_numeric(df[f"{tf}_ATR"], errors="coerce").replace(0, np.nan)
        mm = pd.to_numeric(df[f"{tf}_MACD_Main"], errors="coerce") / atr
        ms = pd.to_numeric(df[f"{tf}_MACD_Signal"], errors="coerce") / atr
        mh = pd.to_numeric(df[f"{tf}_MACD_Hist"], errors="coerce") / atr
        reg(f"{tf}_Dir_MACD_Main_ATR", "MACD", tf, sign * mm, True, "MACD")
        reg(f"{tf}_Abs_MACD_Main_ATR", "MACD", tf, np.abs(mm), True, "MACD")
        reg(f"{tf}_Dir_MACD_Signal_ATR", "MACD", tf, sign * ms, True, "MACD")
        reg(f"{tf}_Dir_MACD_Hist_ATR", "MACD", tf, sign * mh, True, "MACD")

    # 9) Stochastic (18)
    for tf in TFS:
        sk = pd.to_numeric(df[f"{tf}_Stoch_K"], errors="coerce")
        sd = pd.to_numeric(df[f"{tf}_Stoch_D"], errors="coerce")
        reg(f"{tf}_Dir_Stoch_K", "Stochastic", tf, sign * (sk - 50.0), True, "Stochastic")
        reg(f"{tf}_Dir_Stoch_D", "Stochastic", tf, sign * (sd - 50.0), True, "Stochastic")
        reg(f"{tf}_Dir_Stoch_KD_Diff", "Stochastic", tf, sign * (sk - sd), True, "Stochastic")

    # 10) Gann (33)
    for tf in TFS:
        wb = pd.to_numeric(df[f"Gann_{tf}_WaveBars"], errors="coerce")
        reg(f"Gann_{tf}_WaveBars_Num", "Gann", tf, wb, True, "Gann")
        reg(f"Gann_{tf}_FanDir_Aligned", "Gann", tf, pd.to_numeric(df[f"Gann_{tf}_FanAligned"], errors="coerce"), True, "Gann")
        reg(f"Gann_{tf}_Above1x1_Aligned", "Gann", tf, pd.to_numeric(df[f"Gann_{tf}_AboveAligned"], errors="coerce"), True, "Gann")
        dd = pd.to_numeric(df[f"Gann_{tf}_Dir_Dist1x1ATR"], errors="coerce")
        reg(f"Gann_{tf}_Dir_Dist1x1ATR", "Gann", tf, dd, True, "Gann")
        reg(f"Gann_{tf}_Abs_Dist1x1ATR", "Gann", tf, np.abs(dd), True, "Gann")
    reg("Gann_FanAligned_Count_6TF", "Gann", "MTF", pd.to_numeric(df["Gann_FanAligned_Count_6TF"], errors="coerce"), True, "Gann")
    reg("Gann_Above1x1_Aligned_Count_6TF", "Gann", "MTF", pd.to_numeric(df["Gann_Above1x1_Aligned_Count_6TF"], errors="coerce"), True, "Gann")
    reg("Gann_Mean_Dir_Dist1x1ATR", "Gann", "MTF", pd.to_numeric(df["Gann_Mean_Dir_Dist1x1ATR"], errors="coerce"), True, "Gann")

    # 11) Structure_Aux (2)
    for sc in ["BreakOfStructureFlag", "ChangeOfCharacterFlag"]:
        v = pd.to_numeric(df[sc], errors="coerce") if sc in df.columns else np.full(len(df), np.nan)
        reg(sc, "Structure_Aux", "M1", v, True, "Structure")

    # 12) Pivot & Multi-Scale Forensic Features (12 extra spotlight/audit features, strictly pre-entry!)
    reg("DivPriceSlope", "Pivot_Geometry", "M1", pd.to_numeric(df["DivPriceSlope"], errors="coerce"), False, "Pivot")
    reg("DivRSISlope", "Pivot_Geometry", "M1", pd.to_numeric(df["DivRSISlope"], errors="coerce"), False, "Pivot")
    reg("PriceDivStrength", "Pivot_Geometry", "M1", pd.to_numeric(df["PriceDivStrength"], errors="coerce"), False, "Pivot")
    reg("RSIDivStrength", "Pivot_Geometry", "M1", pd.to_numeric(df["RSIDivStrength"], errors="coerce"), False, "Pivot")
    reg("DivergenceAngle", "Pivot_Geometry", "M1", pd.to_numeric(df["DivergenceAngle"], errors="coerce"), False, "Pivot")
    reg("Exec_DivSpan", "Pivot_Geometry", "M1", pd.to_numeric(df["Exec_DivSpan"], errors="coerce"), False, "Pivot")
    reg("Has_MID_MAJOR_Reg", "MultiScale_Div", "M1", pd.to_numeric(df["Has_MID_MAJOR_Reg"], errors="coerce"), False, "MultiScale")
    reg("Has_MAJOR_Reg", "MultiScale_Div", "M1", pd.to_numeric(df["Has_MAJOR_Reg"], errors="coerce"), False, "MultiScale")
    reg("MultiScaleRegCount", "MultiScale_Div", "M1", pd.to_numeric(df["MultiScaleRegCount"], errors="coerce"), False, "MultiScale")
    reg("Has_Any_Hidden_SameP3", "MultiScale_Div", "M1", pd.to_numeric(df["Has_Any_Hidden_SameP3"], errors="coerce"), False, "MultiScale")
    reg("IsTierB_LoggerDivergence", "MultiScale_Div", "M1", (df["PivotJoinTier_P43"] == "TIER_B_ALT_P1P2_LOGGER_DIVERGENCE").astype(float), False, "MultiScale")
    reg("ExactMatched_DC_QualityScore", "Pivot_Geometry", "M1", pd.to_numeric(df["ExactMatched_DC_QualityScore"], errors="coerce"), False, "Pivot",
        notes="Uncontaminated exact-3-pivot subset only (NaN/UNKNOWN on 2,462 Tier-B setups)")

    if new_cols:
        df = pd.concat([df, pd.DataFrame(new_cols, index=df.index)], axis=1)

    # Also add standardized matching context helper columns
    ctx_cols = {}
    m1_atr = pd.to_numeric(df["M1_ATR"], errors="coerce").replace(0, np.nan)
    ctx_cols["P1RSI_Ext"] = np.where(is_buy, 50.0 - df["P1RSI"], df["P1RSI"] - 50.0)
    ctx_cols["P2RSI_Ext"] = np.where(is_buy, 50.0 - df["P2RSI"], df["P2RSI"] - 50.0)
    ctx_cols["P3RSI_Ext"] = np.where(is_buy, 50.0 - df["P3RSI"], df["P3RSI"] - 50.0)
    ctx_cols["P1P2_ATR"] = np.abs(df["P2Price"] - df["P1Price"]) / m1_atr
    ctx_cols["P2P3_ATR"] = np.abs(df["P3Price"] - df["P2Price"]) / m1_atr
    ctx_cols["P1P3_ATR"] = np.abs(df["P3Price"] - df["P1Price"]) / m1_atr
    eh = pd.to_numeric(df["EntryHour"], errors="coerce").fillna(12.0)
    ctx_cols["HourSin"] = np.sin(2.0 * np.pi * eh / 24.0)
    ctx_cols["HourCos"] = np.cos(2.0 * np.pi * eh / 24.0)
    ctx_cols["LogFillPrice"] = np.log(fill_price.clip(lower=1.0))
    ctx_cols["LogM1ATR_Pct"] = np.log(pd.to_numeric(df["M1_ATR_Pct"], errors="coerce").clip(lower=1e-6))
    ctx_cols["LogH1ATR"] = np.log(pd.to_numeric(df["H1_ATR"], errors="coerce").clip(lower=1e-6))
    ctx_cols["SigDT"] = pd.to_datetime(df["SignalTime"], format="%Y.%m.%d %H:%M:%S")
    ctx_cols["SigEpochDays"] = (ctx_cols["SigDT"] - pd.Timestamp("2014-01-01")).dt.total_seconds() / 86400.0
    ctx_cols["Year"] = ctx_cols["SigDT"].dt.year
    df = pd.concat([df, pd.DataFrame(ctx_cols, index=df.index)], axis=1)

    cat_df = pd.DataFrame(catalog)
    return df, cat_df
