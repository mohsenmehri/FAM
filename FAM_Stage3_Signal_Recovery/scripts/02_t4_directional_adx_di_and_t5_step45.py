#!/usr/bin/env python3
"""
FAM Stage 3 — Signal Recovery & Filter Replacement
Script 02: Task T4 (6-TF Directional ADX & DI: WITH vs AGAINST)
         + Task T5 (Forensic Mechanics of Reaching Steps 4 & 5)

Strict Scientific Compliance:
- Pure forensic & statistical analysis; ZERO threshold optimization (T9).
- Evaluates directional ADX/DI strictly separating WITH (DI_Aligned > 0) vs AGAINST (DI_Aligned < 0)
  across all 6 timeframes (M1, M5, M15, M30, H1, H4) on New6 (7,637 raw & 2,151 completed),
  historical d6341 (6,340 completed), and historical d5742 (5,741 completed).
- Deep conditional forensics of Step 1 -> 2 -> 3 -> 4 -> 5 -> STOP progression.
"""

from __future__ import annotations

import pathlib
import numpy as np
import pandas as pd
from scipy import stats

REPO_ROOT = pathlib.Path("/home/user/FAM")
CACHE_DIR = pathlib.Path("/tmp/fam_stage3_raw/cache")
RAW_NEW6 = pathlib.Path("/tmp/fam_stage3_raw/new6/extracted/Files")
OUT_DIR = REPO_ROOT / "FAM_Stage3_Signal_Recovery" / "results"
OUT_DIR.mkdir(parents=True, exist_ok=True)

TFS = ["M1", "M5", "M15", "M30", "H1", "H4"]


def fast_auc(y_bin: np.ndarray, x: np.ndarray) -> float:
    valid = np.isfinite(x) & np.isfinite(y_bin)
    y = y_bin[valid].astype(int)
    v = x[valid]
    n1 = int((y == 1).sum())
    n0 = int((y == 0).sum())
    if n1 == 0 or n0 == 0:
        return np.nan
    ranks = stats.rankdata(v)
    u = ranks[y == 1].sum() - n1 * (n1 + 1) / 2.0
    return float(u / (n1 * n0))


def bucket_metrics(df: pd.DataFrame, mask: np.ndarray, total_n: int) -> dict:
    sub = df.loc[mask]
    n = len(sub)
    if n == 0:
        return {
            "N": 0, "Share_Pct": 0.0, "Stops": 0, "StopRate_Pct": np.nan,
            "Step4P": 0, "Step4P_Pct": np.nan, "Step5": 0, "Step5_Pct": np.nan,
            "Net_USD": 0.0, "Exp_USD": np.nan, "PF": np.nan,
        }
    st = int((sub["FinalEvent"] == "STOP").sum())
    s4 = int((sub["MaxStep"] >= 4).sum())
    s5 = int((sub["MaxStep"] >= 5).sum())
    p = sub["FinalProfit"].to_numpy(dtype=np.float64)
    gp = float(p[p > 0].sum())
    gl = float(-p[p < 0].sum())
    pf = gp / gl if gl > 0 else np.inf
    return {
        "N": int(n),
        "Share_Pct": round(100.0 * n / total_n, 2),
        "Stops": st,
        "StopRate_Pct": round(100.0 * st / n, 4),
        "Step4P": s4,
        "Step4P_Pct": round(100.0 * s4 / n, 2),
        "Step5": s5,
        "Step5_Pct": round(100.0 * s5 / n, 2),
        "Net_USD": round(float(p.sum()), 2),
        "Exp_USD": round(float(p.mean()), 4),
        "PF": round(pf, 4),
    }


def load_new6_full_features() -> pd.DataFrame:
    """Load complete 463-column RX_Features + RX_Labels + FAM_R35D for New6 2,151 completed setups."""
    parts = []
    for idx, (fp, lp, r35p, sgp) in enumerate(zip(
        sorted(RAW_NEW6.glob("RX_*_Features.csv")),
        sorted(RAW_NEW6.glob("RX_*_Labels.csv")),
        sorted(RAW_NEW6.glob("FAM_R35D_*.csv")),
        sorted(RAW_NEW6.glob("Phase5_SignalGate_*.csv")),
    )):
        ff = pd.read_csv(fp, low_memory=False)
        ll = pd.read_csv(lp, low_memory=False)
        r35 = pd.read_csv(r35p, low_memory=False)
        sg = pd.read_csv(sgp, low_memory=False)
        sg_op = sg[sg["SetupID"] > 0][["SetupID", "GannAligned", "RSI_M5_Slope5", "ReferencePrice"]].copy()
        m = (
            ff.merge(ll, on="SetupID", suffixes=("", "_lbl"))
            .merge(r35, on="SetupID", how="left", suffixes=("", "_r35"))
            .merge(sg_op, on="SetupID", how="left", suffixes=("", "_sg"))
        )
        m["Batch"] = f"B{idx + 1}"
        parts.append(m)
    df = pd.concat(parts, ignore_index=True)
    comp = df[df["FinalEvent"].isin(["TP", "STOP"])].copy().reset_index(drop=True)
    is_buy = (comp["Direction"] == "BUY").to_numpy()
    extra = {
        "D_bps": 10000.0 * comp["ATRDistance"] / comp["FillPrice"],
        "Signed_M5_RSISlope5": np.where(is_buy, comp["M5_RSISlope5"], -comp["M5_RSISlope5"]),
        "D_to_M1_ATR": comp["ATRDistance"] / np.maximum(comp["M1_ATR"], 1e-6),
        "D_to_M5_ATR": comp["ATRDistance"] / np.maximum(comp["M5_ATR"], 1e-6),
        "D_to_M15_ATR": comp["ATRDistance"] / np.maximum(comp["M15_ATR"], 1e-6),
        "D_to_M30_ATR": comp["ATRDistance"] / np.maximum(comp["M30_ATR"], 1e-6),
        "D_to_H1_ATR": comp["ATRDistance"] / np.maximum(comp["H1_ATR"], 1e-6),
        "D_to_H4_ATR": comp["ATRDistance"] / np.maximum(comp["H4_ATR"], 1e-6),
        "M15_ATR_bps": 10000.0 * comp["M15_ATR"] / comp["FillPrice"],
        "H1_ATR_bps": 10000.0 * comp["H1_ATR"] / comp["FillPrice"],
        "H4_ATR_bps": 10000.0 * comp["H4_ATR"] / comp["FillPrice"],
        "MAE_in_D": comp["MAEPriceFromFirstFill"] / np.maximum(comp["ATRDistance"], 1e-6),
        "MFE_in_D": comp["MFEPriceFromFirstFill"] / np.maximum(comp["ATRDistance"], 1e-6),
        "Step2_Offset_D": np.abs(comp["Step2Level"] - comp["FillPrice"]) / np.maximum(comp["ATRDistance"], 1e-6),
        "Step3_Offset_D": np.abs(comp["Step3Level"] - comp["FillPrice"]) / np.maximum(comp["ATRDistance"], 1e-6),
        "Step4_Offset_D": np.abs(comp["Step4Level"] - comp["FillPrice"]) / np.maximum(comp["ATRDistance"], 1e-6),
        "Step5_Offset_D": np.abs(comp["Step5Level"] - comp["FillPrice"]) / np.maximum(comp["ATRDistance"], 1e-6),
        "DurationMinutes": (
            pd.to_datetime(comp["CloseTime"], format="%Y.%m.%d %H:%M:%S")
            - pd.to_datetime(comp["Step1FillTime"], format="%Y.%m.%d %H:%M:%S")
        ).dt.total_seconds() / 60.0,
        "Year": comp["Step1FillTime"].astype(str).str.slice(0, 4).astype(int),
    }
    for tf in TFS:
        di_al = np.where(is_buy, comp[f"{tf}_DIPlus"] - comp[f"{tf}_DIMinus"], comp[f"{tf}_DIMinus"] - comp[f"{tf}_DIPlus"])
        extra[f"{tf}_DI_Aligned_Calc"] = di_al
        extra[f"{tf}_ADX_AgainstOnly"] = np.where(di_al < 0.0, comp[f"{tf}_ADX"], 0.0)
        extra[f"{tf}_ADX_WithOnly"] = np.where(di_al > 0.0, comp[f"{tf}_ADX"], 0.0)
    comp = pd.concat([comp, pd.DataFrame(extra)], axis=1)
    comp["Pass_M14"] = (
        (comp["M30_ADXSlope5"] <= 0.50) & (comp["M15_ADX_AgainstOnly"] <= 30.0) & (comp["D_bps"] <= 22.0)
    ).fillna(False)
    comp["Pass_M14_NoDbps"] = ((comp["M30_ADXSlope5"] <= 0.50) & (comp["M15_ADX_AgainstOnly"] <= 30.0)).fillna(False)
    comp["Pass_S01"] = ((comp["M15_ADX_AgainstOnly"] <= 30.0) & (comp["D_bps"] <= 22.0)).fillna(False)
    return comp


def run_t4_directional_adx_di(n6_7637: pd.DataFrame, comp_n6: pd.DataFrame, comp_d63: pd.DataFrame, comp_d57: pd.DataFrame) -> pd.DataFrame:
    """Task T4: Directional ADX & DI across all 6 TFs (WITH vs AGAINST strictly separated)."""
    rows = []

    # Part A: Distribution on ALL 7,637 raw New6 signals (ALLOW vs REJECT vs BYPASSED)
    for seg_name, sub_df in [
        ("New6_ALL_7637", n6_7637),
        ("New6_ALLOW_2153", n6_7637[n6_7637["GateDecision"] == "ALLOW"]),
        ("New6_REJECT_5219", n6_7637[n6_7637["GateDecision"] == "REJECT_FILTER"]),
        ("New6_BYPASSED_265", n6_7637[n6_7637["GateDecision"] == "BYPASSED"]),
    ]:
        tot = len(sub_df)
        for tf in TFS:
            di = sub_df[f"{tf}_DI_Aligned"].to_numpy()
            adx = sub_df[f"{tf}_ADX"].to_numpy()
            for reg_lbl, msk in [
                ("WITH_ALL (DI>0)", di > 0),
                ("WITH_ADX_LE30", (di > 0) & (adx <= 30)),
                ("WITH_ADX_GT30", (di > 0) & (adx > 30)),
                ("AGAINST_ALL (DI<0)", di < 0),
                ("AGAINST_ADX_LE25", (di < 0) & (adx <= 25)),
                ("AGAINST_ADX_25_30", (di < 0) & (adx > 25) & (adx <= 30)),
                ("AGAINST_ADX_GT30", (di < 0) & (adx > 30)),
            ]:
                cnt = int(msk.sum())
                rows.append({
                    "Dataset": seg_name,
                    "Timeframe": tf,
                    "Regime": reg_lbl,
                    "N": cnt,
                    "Share_Pct": round(100.0 * cnt / tot, 2) if tot else np.nan,
                    "Mean_ADX": round(float(adx[msk].mean()), 2) if cnt > 0 else np.nan,
                    "Stops": np.nan, "StopRate_Pct": np.nan,
                    "Step4P": np.nan, "Step4P_Pct": np.nan,
                    "Step5": np.nan, "Step5_Pct": np.nan,
                    "Net_USD": np.nan, "Exp_USD": np.nan, "PF": np.nan,
                    "HighADX_With_vs_Against_StopFisher_p2": np.nan,
                    "HighADX_With_vs_Against_Step4Fisher_p2": np.nan,
                })

    # Part B: Executed outcomes by 6-TF WITH vs AGAINST on New6_2151, d6341_6340, d5742_5741, and d6341_T01_REJECTED_4438!
    datasets = [
        ("New6_Completed_2151", comp_n6),
        ("Hist_d6341_Completed_6340", comp_d63),
        ("Hist_d6341_T01_Rejected_4438", comp_d63[~comp_d63["Pass_T01"]].copy()),
        ("Hist_d5742_Completed_5741", comp_d57),
    ]
    for dname, ddf in datasets:
        tot = len(ddf)
        for tf in TFS:
            di_col = f"{tf}_DI_Aligned_Calc" if f"{tf}_DI_Aligned_Calc" in ddf.columns else f"{tf}_DI_Aligned"
            di = ddf[di_col].to_numpy(dtype=np.float64)
            adx = ddf[f"{tf}_ADX"].to_numpy(dtype=np.float64)
            m_with_hi = (di > 0) & (adx > 30)
            m_ag_hi = (di < 0) & (adx > 30)

            # Exact 2-sided Fisher test: High ADX WITH (>30) vs High ADX AGAINST (>30)
            def fisher_pair(col_cond: np.ndarray) -> float:
                n_w, n_a = int(m_with_hi.sum()), int(m_ag_hi.sum())
                if n_w == 0 or n_a == 0:
                    return np.nan
                k_w = int(col_cond[m_with_hi].sum())
                k_a = int(col_cond[m_ag_hi].sum())
                _, p = stats.fisher_exact([[k_w, n_w - k_w], [k_a, n_a - k_a]], alternative="two-sided")
                return round(float(p), 6)

            p_stop_hi = fisher_pair((ddf["FinalEvent"] == "STOP").to_numpy())
            p_s4_hi = fisher_pair((ddf["MaxStep"] >= 4).to_numpy())

            regimes = [
                ("WITH_ALL (DI>0)", di > 0),
                ("WITH_ADX_LE25", (di > 0) & (adx <= 25)),
                ("WITH_ADX_25_30", (di > 0) & (adx > 25) & (adx <= 30)),
                ("WITH_ADX_GT30", m_with_hi),
                ("AGAINST_ALL (DI<0)", di < 0),
                ("AGAINST_ADX_LE25", (di < 0) & (adx <= 25)),
                ("AGAINST_ADX_25_30", (di < 0) & (adx > 25) & (adx <= 30)),
                ("AGAINST_ADX_GT30", m_ag_hi),
                ("UNSIGNED_ADX_GT30", adx > 30),
            ]
            for reg_lbl, msk in regimes:
                bm = bucket_metrics(ddf, msk, tot)
                rows.append({
                    "Dataset": dname,
                    "Timeframe": tf,
                    "Regime": reg_lbl,
                    "N": bm["N"],
                    "Share_Pct": bm["Share_Pct"],
                    "Mean_ADX": round(float(adx[msk].mean()), 2) if bm["N"] > 0 else np.nan,
                    "Stops": bm["Stops"],
                    "StopRate_Pct": bm["StopRate_Pct"],
                    "Step4P": bm["Step4P"],
                    "Step4P_Pct": bm["Step4P_Pct"],
                    "Step5": bm["Step5"],
                    "Step5_Pct": bm["Step5_Pct"],
                    "Net_USD": bm["Net_USD"],
                    "Exp_USD": bm["Exp_USD"],
                    "PF": bm["PF"],
                    "HighADX_With_vs_Against_StopFisher_p2": p_stop_hi if reg_lbl in ("WITH_ADX_GT30", "AGAINST_ADX_GT30") else np.nan,
                    "HighADX_With_vs_Against_Step4Fisher_p2": p_s4_hi if reg_lbl in ("WITH_ADX_GT30", "AGAINST_ADX_GT30") else np.nan,
                })

    out = pd.DataFrame(rows)
    out.to_csv(OUT_DIR / "04_t4_directional_adx_di_6tf_with_vs_against.csv", index=False)
    return out


def run_t5_step45_forensics(comp_n6: pd.DataFrame, comp_d63: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Task T5: Deep forensic anatomy of Step 4 & Step 5 entries and progression chain."""
    # Part 1: Conditional step transition chains across scenarios & datasets
    chain_rows = []
    configs = [
        ("New6_2151", "A0_Control_T01", comp_n6, np.ones(len(comp_n6), dtype=bool)),
        ("New6_2151", "A1_T01+M14", comp_n6, comp_n6["Pass_M14"].to_numpy()),
        ("New6_2151", "A1_Removed_by_M14", comp_n6, ~comp_n6["Pass_M14"].to_numpy()),
        ("New6_2151", "A2_T01+M14_NoDbps", comp_n6, comp_n6["Pass_M14_NoDbps"].to_numpy()),
        ("New6_2151", "A3_T01+S01", comp_n6, comp_n6["Pass_S01"].to_numpy()),
        ("Hist_d6341_6340", "Unfiltered_Base", comp_d63, np.ones(len(comp_d63), dtype=bool)),
        ("Hist_d6341_6340", "A0_T01_Only", comp_d63, comp_d63["Pass_T01"].to_numpy()),
        ("Hist_d6341_6340", "Rejected_by_T01", comp_d63, ~comp_d63["Pass_T01"].to_numpy()),
        ("Hist_d6341_6340", "A1_T01+M14", comp_d63, (comp_d63["Pass_T01"] & comp_d63["Pass_M14"]).to_numpy()),
        ("Hist_d6341_6340", "A4_Replace_M14", comp_d63, comp_d63["Pass_M14"].to_numpy()),
        ("Hist_d6341_6340", "A5_Replace_S01", comp_d63, comp_d63["Pass_S01"].to_numpy()),
    ]
    for dname, grp, df, msk in configs:
        s = df.loc[msk]
        n = len(s)
        s1_only = int((s["MaxStep"] == 1).sum())
        s2p = int((s["MaxStep"] >= 2).sum())
        s3p = int((s["MaxStep"] >= 3).sum())
        s4p = int((s["MaxStep"] >= 4).sum())
        s5 = int((s["MaxStep"] >= 5).sum())
        st_s3 = int(((s["MaxStep"] == 3) & (s["FinalEvent"] == "STOP")).sum())
        st_s4 = int(((s["MaxStep"] == 4) & (s["FinalEvent"] == "STOP")).sum())
        st_s5 = int(((s["MaxStep"] == 5) & (s["FinalEvent"] == "STOP")).sum())
        st_all = int((s["FinalEvent"] == "STOP").sum())
        tp_s4_only = int(((s["MaxStep"] == 4) & (s["FinalEvent"] == "TP")).sum())
        tp_s5 = int(((s["MaxStep"] == 5) & (s["FinalEvent"] == "TP")).sum())
        chain_rows.append({
            "Dataset": dname,
            "Segment": grp,
            "N": n,
            "Step1_Only_Pct": round(100.0 * s1_only / n, 2),
            "P_Step2P_Pct": round(100.0 * s2p / n, 2),
            "P_Step3P_Pct": round(100.0 * s3p / n, 2),
            "P_Step4P_Pct": round(100.0 * s4p / n, 2),
            "P_Step5_Pct": round(100.0 * s5 / n, 2),
            "P_S3_given_S2_Pct": round(100.0 * s3p / s2p, 2) if s2p else np.nan,
            "P_S4_given_S3_Pct": round(100.0 * s4p / s3p, 2) if s3p else np.nan,
            "P_S5_given_S4_Pct": round(100.0 * s5 / s4p, 2) if s4p else np.nan,
            "Stops_Total": st_all,
            "StopRate_Pct": round(100.0 * st_all / n, 4),
            "Stops_At_S3": st_s3,
            "Stops_At_S4": st_s4,
            "Stops_At_S5": st_s5,
            "Step4_TP_N": tp_s4_only,
            "Step5_TP_N": tp_s5,
            "P_STOP_given_Step4P_Pct": round(100.0 * (st_s4 + st_s5) / s4p, 2) if s4p else np.nan,
            "P_STOP_given_Step5_Pct": round(100.0 * st_s5 / s5, 2) if s5 else np.nan,
            "Mean_Profit_Step4_TP": round(float(s.loc[(s["MaxStep"] == 4) & (s["FinalEvent"] == "TP"), "FinalProfit"].mean()), 2) if tp_s4_only else np.nan,
            "Mean_Profit_Step5_TP": round(float(s.loc[(s["MaxStep"] == 5) & (s["FinalEvent"] == "TP"), "FinalProfit"].mean()), 2) if tp_s5 else np.nan,
        })

    # Also add MaxStep 1..5 profile breakdown on New6_2151 (exact excursion, duration, D, D_to_H1_ATR, ADX, RSI!)
    for label, sub in [
        ("New6_MaxStep_1_TP", comp_n6[comp_n6["MaxStep"] == 1]),
        ("New6_MaxStep_2_TP", comp_n6[comp_n6["MaxStep"] == 2]),
        ("New6_MaxStep_3_TP", comp_n6[(comp_n6["MaxStep"] == 3) & (comp_n6["FinalEvent"] == "TP")]),
        ("New6_MaxStep_3_STOP", comp_n6[(comp_n6["MaxStep"] == 3) & (comp_n6["FinalEvent"] == "STOP")]),
        ("New6_MaxStep_4_TP", comp_n6[(comp_n6["MaxStep"] == 4) & (comp_n6["FinalEvent"] == "TP")]),
        ("New6_MaxStep_4_STOP", comp_n6[(comp_n6["MaxStep"] == 4) & (comp_n6["FinalEvent"] == "STOP")]),
        ("New6_MaxStep_5_TP", comp_n6[(comp_n6["MaxStep"] == 5) & (comp_n6["FinalEvent"] == "TP")]),
        ("New6_MaxStep_5_STOP", comp_n6[(comp_n6["MaxStep"] == 5) & (comp_n6["FinalEvent"] == "STOP")]),
    ]:
        n = len(sub)
        chain_rows.append({
            "Dataset": "New6_MaxStep_Profile",
            "Segment": label,
            "N": n,
            "Step1_Only_Pct": round(float(sub["ATRDistance"].median()), 3),        # Med D ($)
            "P_Step2P_Pct": round(float(sub["D_bps"].median()), 3),               # Med D_bps
            "P_Step3P_Pct": round(float(sub["D_to_M15_ATR"].median()), 3),        # Med D / M15_ATR
            "P_Step4P_Pct": round(float(sub["D_to_H1_ATR"].median()), 3),         # Med D / H1_ATR
            "P_Step5_Pct": round(float(sub["FillPrice"].median()), 2),            # Med Gold Price
            "P_S3_given_S2_Pct": round(float(sub["M15_ADX_AgainstOnly"].median()), 2),
            "P_S4_given_S3_Pct": round(float(sub["M30_ADXSlope5"].median()), 3),
            "P_S5_given_S4_Pct": round(float(sub["DI_AgainstCount"].mean()), 2),
            "Stops_Total": int((sub["FinalEvent"] == "STOP").sum()),
            "StopRate_Pct": round(float(sub["MAE_in_D"].median()), 2),            # Med MAE in D multiples!
            "Stops_At_S3": int(round(float(sub["DurationMinutes"].median()))),    # Med Duration (min)
            "Stops_At_S4": int(round(float(sub["MAEMoney"].median()))),           # Med MAE ($)
            "Stops_At_S5": int(round(float(sub["FinalProfit"].sum()))),           # Total Net ($)
            "Step4_TP_N": int(sub["Pass_M14"].sum()),                             # Kept by M14
            "Step5_TP_N": int(sub["Pass_S01"].sum()),                             # Kept by S01
            "P_STOP_given_Step4P_Pct": round(100.0 * sub["Pass_M14"].mean(), 2),  # % Kept by M14
            "P_STOP_given_Step5_Pct": round(float(sub["Signed_M5_RSISlope5"].median()), 3),
            "Mean_Profit_Step4_TP": round(float(sub["FinalProfit"].mean()), 2),
            "Mean_Profit_Step5_TP": round(float(sub["SpreadToLadderD"].median()), 4),
        })

    chain_df = pd.DataFrame(chain_rows)
    chain_df.to_csv(OUT_DIR / "05_t5_step4_step5_forensic_mechanics.csv", index=False)

    # Part 2: Feature-driver screening for Step4+, Step5, STOP, and Conditional (Step5|Step4+) & (STOP|Step4+)
    # Tested on BOTH New6_2151 AND Hist_d6341_6340 (strictly diagnostic — ZERO threshold fitting per T9!)
    # First enrich comp_d63 with D_to_*_ATR ratios
    d63_extra = {
        "D_to_M1_ATR": comp_d63["ATRDistance"] / np.maximum(comp_d63["M1_ATR"], 1e-6),
        "D_to_M15_ATR": comp_d63["ATRDistance"] / np.maximum(comp_d63["M15_ATR"], 1e-6),
        "D_to_H1_ATR": comp_d63["ATRDistance"] / np.maximum(comp_d63["H1_ATR"], 1e-6),
        "D_to_H4_ATR": comp_d63["ATRDistance"] / np.maximum(comp_d63["H4_ATR"], 1e-6),
        "M15_ATR_bps": 10000.0 * comp_d63["M15_ATR"] / comp_d63["FillPrice"],
        "H1_ATR_bps": 10000.0 * comp_d63["H1_ATR"] / comp_d63["FillPrice"],
        "H4_ATR_bps": 10000.0 * comp_d63["H4_ATR"] / comp_d63["FillPrice"],
    }
    comp_d63_enr = pd.concat([comp_d63, pd.DataFrame(d63_extra)], axis=1)

    features = [
        # Grid scale / relative spacing
        ("ATRDistance", "Grid_Scale"),
        ("D_bps", "Grid_Scale"),
        ("D_to_M1_ATR", "Grid_Scale_Ratio"),
        ("D_to_M15_ATR", "Grid_Scale_Ratio"),
        ("D_to_H1_ATR", "Grid_Scale_Ratio"),
        ("D_to_H4_ATR", "Grid_Scale_Ratio"),
        ("FillPrice", "Market_Price_Vol"),
        ("M15_ATR_bps", "Market_Price_Vol"),
        ("H1_ATR_bps", "Market_Price_Vol"),
        ("H4_ATR_bps", "Market_Price_Vol"),
        ("SpreadPoints", "Cost_Microstructure"),
        ("SpreadToLadderD", "Cost_Microstructure"),
        # Momentum / T01 / Divergence
        ("Signed_M5_RSISlope5", "Momentum_T01"),
        ("DivSpan", "Divergence_Geom"),
        ("PriceDivStrength", "Divergence_Geom"),
        ("RSIDivStrength", "Divergence_Geom"),
        ("DivergenceAngle", "Divergence_Geom"),
        # Directional ADX & DI & Slope
        ("DI_AgainstCount", "Trend_DI"),
        ("TrendAgainstCount", "Trend_EMA"),
        ("M15_ADX", "Trend_ADX_Unsigned"),
        ("M15_ADX_AgainstOnly", "Trend_ADX_Directional"),
        ("M30_ADX_AgainstOnly", "Trend_ADX_Directional"),
        ("H1_ADX_AgainstOnly", "Trend_ADX_Directional"),
        ("H4_ADX_AgainstOnly", "Trend_ADX_Directional"),
        ("M15_ADXSlope5", "Trend_ADX_Slope"),
        ("M30_ADXSlope5", "Trend_ADX_Slope"),
        ("H1_ADXSlope5", "Trend_ADX_Slope"),
        ("H4_ADXSlope5", "Trend_ADX_Slope"),
        # Room / EMA / Session
        ("RoomAgainstATR_H1", "Room_Structure"),
        ("RoomAgainstATR_H4", "Room_Structure"),
        ("CounterEMA200", "Room_Structure"),
        ("IsAsia", "Session"),
        ("IsLondon", "Session"),
        ("IsNewYork", "Session"),
        ("IsOverlap", "Session"),
    ]

    drv_rows = []
    for dname, ddf in [("New6_2151", comp_n6), ("Hist_d6341_6340", comp_d63_enr)]:
        y_s4 = (ddf["MaxStep"] >= 4).to_numpy(dtype=int)
        y_s5 = (ddf["MaxStep"] >= 5).to_numpy(dtype=int)
        y_st = (ddf["FinalEvent"] == "STOP").to_numpy(dtype=int)
        s4_df = ddf[ddf["MaxStep"] >= 4]
        y_s5_g_s4 = (s4_df["MaxStep"] >= 5).to_numpy(dtype=int)
        y_st_g_s4 = (s4_df["FinalEvent"] == "STOP").to_numpy(dtype=int)

        for feat, fam in features:
            if feat not in ddf.columns:
                continue
            vals = ddf[feat].to_numpy(dtype=np.float64)
            valid = np.isfinite(vals)
            if valid.sum() < 100:
                continue
            auc_s4 = fast_auc(y_s4, vals)
            auc_s5 = fast_auc(y_s5, vals)
            auc_st = fast_auc(y_st, vals)
            vals_s4 = s4_df[feat].to_numpy(dtype=np.float64)
            auc_s5_g_s4 = fast_auc(y_s5_g_s4, vals_s4)
            auc_st_g_s4 = fast_auc(y_st_g_s4, vals_s4)

            # Mann-Whitney p for Step4+ vs Step1-3 and STOP vs TP
            g1 = vals[valid & (y_s4 == 1)]
            g0 = vals[valid & (y_s4 == 0)]
            _, p_s4 = stats.mannwhitneyu(g1, g0, alternative="two-sided") if (len(g1) > 0 and len(g0) > 0) else (np.nan, np.nan)
            st1 = vals[valid & (y_st == 1)]
            st0 = vals[valid & (y_st == 0)]
            _, p_st = stats.mannwhitneyu(st1, st0, alternative="two-sided") if (len(st1) > 0 and len(st0) > 0) else (np.nan, np.nan)

            # Q1 (lowest 20%) vs Q5 (highest 20%) Step4+, Step5, Stop rates (for non-binary features)
            uniq = np.unique(vals[valid])
            if len(uniq) > 4:
                q20, q80 = np.nanquantile(vals[valid], [0.20, 0.80])
                m_lo = valid & (vals <= q20)
                m_hi = valid & (vals >= q80)
                q1_s4 = round(100.0 * y_s4[m_lo].mean(), 2) if m_lo.sum() else np.nan
                q5_s4 = round(100.0 * y_s4[m_hi].mean(), 2) if m_hi.sum() else np.nan
                q1_s5 = round(100.0 * y_s5[m_lo].mean(), 2) if m_lo.sum() else np.nan
                q5_s5 = round(100.0 * y_s5[m_hi].mean(), 2) if m_hi.sum() else np.nan
                q1_st = round(100.0 * y_st[m_lo].mean(), 3) if m_lo.sum() else np.nan
                q5_st = round(100.0 * y_st[m_hi].mean(), 3) if m_hi.sum() else np.nan
            else:
                m_lo = valid & (vals == uniq[0])
                m_hi = valid & (vals == uniq[-1])
                q1_s4 = round(100.0 * y_s4[m_lo].mean(), 2) if m_lo.sum() else np.nan
                q5_s4 = round(100.0 * y_s4[m_hi].mean(), 2) if m_hi.sum() else np.nan
                q1_s5 = round(100.0 * y_s5[m_lo].mean(), 2) if m_lo.sum() else np.nan
                q5_s5 = round(100.0 * y_s5[m_hi].mean(), 2) if m_hi.sum() else np.nan
                q1_st = round(100.0 * y_st[m_lo].mean(), 3) if m_lo.sum() else np.nan
                q5_st = round(100.0 * y_st[m_hi].mean(), 3) if m_hi.sum() else np.nan

            drv_rows.append({
                "Dataset": dname,
                "Feature": feat,
                "Family": fam,
                "AUROC_Step4P": round(auc_s4, 4),
                "AbsLift_Step4P": round(abs(auc_s4 - 0.5), 4),
                "MW_p_Step4P": round(float(p_s4), 6),
                "AUROC_Step5": round(auc_s5, 4),
                "AUROC_STOP": round(auc_st, 4),
                "MW_p_STOP": round(float(p_st), 6),
                "AUROC_Step5_given_Step4P": round(auc_s5_g_s4, 4) if not np.isnan(auc_s5_g_s4) else np.nan,
                "AUROC_STOP_given_Step4P": round(auc_st_g_s4, 4) if not np.isnan(auc_st_g_s4) else np.nan,
                "Q1_Step4P_Pct": q1_s4,
                "Q5_Step4P_Pct": q5_s4,
                "Q1_Step5_Pct": q1_s5,
                "Q5_Step5_Pct": q5_s5,
                "Q1_StopRate_Pct": q1_st,
                "Q5_StopRate_Pct": q5_st,
            })

    drv_df = pd.DataFrame(drv_rows).sort_values(["Dataset", "AbsLift_Step4P"], ascending=[True, False])
    drv_df.to_csv(OUT_DIR / "05b_t5_step_progression_feature_drivers.csv", index=False)
    return chain_df, drv_df


def main() -> None:
    print("[1/3] Loading cached datasets & full New6 463-column features...")
    n6_7637 = pd.read_pickle(CACHE_DIR / "new6_all_7637.pkl")
    d63 = pd.read_pickle(CACHE_DIR / "d6341_all.pkl")
    d57 = pd.read_pickle(CACHE_DIR / "d5742_all.pkl")
    comp_n6 = load_new6_full_features()
    comp_d63 = d63[d63["FinalEvent"].isin(["TP", "STOP"])].copy().reset_index(drop=True)
    comp_d57 = d57[d57["FinalEvent"].isin(["TP", "STOP", "EMA"])].copy().reset_index(drop=True)

    # Save enriched comp_n6 to cache for Script 03
    comp_n6.to_pickle(CACHE_DIR / "new6_comp_2151_full.pkl")

    print("[2/3] Running T4 — 6-TF Directional ADX & DI (WITH vs AGAINST)...")
    t4_df = run_t4_directional_adx_di(n6_7637, comp_n6, comp_d63, comp_d57)

    print("[3/3] Running T5 — Forensic Step 4 & Step 5 Progression Mechanics...")
    chain_df, drv_df = run_t5_step45_forensics(comp_n6, comp_d63)

    print("\n=== T4 HEADLINE: HIGH ADX (>30) WITH vs AGAINST ACROSS 6 TFs ===")
    for ds in ["New6_Completed_2151", "Hist_d6341_Completed_6340", "Hist_d5742_Completed_5741"]:
        sub = t4_df[(t4_df["Dataset"] == ds) & (t4_df["Regime"].isin(["WITH_ADX_GT30", "AGAINST_ADX_GT30"]))]
        print(f"\n--- {ds} ---")
        print(sub[["Timeframe", "Regime", "N", "Stops", "StopRate_Pct", "Step4P_Pct", "Step5_Pct", "Net_USD", "PF", "HighADX_With_vs_Against_StopFisher_p2"]].to_string(index=False))

    print("\n=== T4 DIAGNOSTIC: Hist_d6341 T01-REJECTED (4,438) WITH vs AGAINST ===")
    sub_rej = t4_df[(t4_df["Dataset"] == "Hist_d6341_T01_Rejected_4438") & (t4_df["Regime"].isin(["WITH_ALL (DI>0)", "AGAINST_ALL (DI<0)", "WITH_ADX_GT30", "AGAINST_ADX_GT30"]))]
    print(sub_rej[["Timeframe", "Regime", "N", "Stops", "StopRate_Pct", "Step4P_Pct", "Step5_Pct", "Net_USD", "PF"]].to_string(index=False))

    print("\n=== T5 CONDITIONAL STEP TRANSITION CHAINS ===")
    print(chain_df[chain_df["Dataset"] != "New6_MaxStep_Profile"][[
        "Dataset", "Segment", "N", "P_Step4P_Pct", "P_Step5_Pct", "P_S4_given_S3_Pct", "P_S5_given_S4_Pct",
        "Stops_Total", "Stops_At_S3", "Stops_At_S4", "Stops_At_S5", "P_STOP_given_Step4P_Pct", "P_STOP_given_Step5_Pct"
    ]].to_string(index=False))

    print("\n=== T5 TOP 15 DRIVERS OF STEP4+ vs STOP (New6_2151) ===")
    print(drv_df[drv_df["Dataset"] == "New6_2151"].head(15)[[
        "Feature", "Family", "AUROC_Step4P", "MW_p_Step4P", "AUROC_Step5", "AUROC_STOP", "AUROC_STOP_given_Step4P",
        "Q1_Step4P_Pct", "Q5_Step4P_Pct", "Q1_StopRate_Pct", "Q5_StopRate_Pct"
    ]].to_string(index=False))

    print("\n=== T5 TOP 15 DRIVERS OF STEP4+ vs STOP (Hist_d6341_6340) ===")
    print(drv_df[drv_df["Dataset"] == "Hist_d6341_6340"].head(15)[[
        "Feature", "Family", "AUROC_Step4P", "MW_p_Step4P", "AUROC_Step5", "AUROC_STOP", "AUROC_STOP_given_Step4P",
        "Q1_Step4P_Pct", "Q5_Step4P_Pct", "Q1_StopRate_Pct", "Q5_StopRate_Pct"
    ]].to_string(index=False))

    print("\n=== EXACT STEP OFFSET GEOMETRY (New6_2151) ===")
    for k in [2, 3, 4, 5]:
        col = f"Step{k}_Offset_D"
        print(f"  {col}: min={comp_n6[col].min():.4f}, median={comp_n6[col].median():.4f}, max={comp_n6[col].max():.4f}")
    print("\n[OK] Script 02 completed cleanly.")


if __name__ == "__main__":
    main()
