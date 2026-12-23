"""
r01_baseline_and_risk_forensics.py
Covers Tasks 1, 6, and 7:
  - Task 1: Complete baseline reconciliation of all 6,341 setups & 105 research stops (+ SetupID=6341 broker stopout)
  - Task 6: MAE, MFE, Time-in-Drawdown (FAM_R35D), Margin Stress, and Real MT5 Post-$300 Virtual Loss (FAM_R36B_FIX2)
  - Task 7: Normalized D research (D_USD, D_bps, D/ATR_M1..H1, Spread/D) across $1,170 -> $5,400 gold regimes
"""
from __future__ import annotations

import pathlib
import numpy as np
import pandas as pd
from r00_common_loader import closed_max_dd_closetime, event_driven_overlap_dd


def _agg_metrics(sub: pd.DataFrame) -> dict:
    n = len(sub)
    if n == 0:
        return {}
    s4 = int(sub["IsStep4Plus"].sum())
    s5 = int(sub["IsStep5"].sum())
    st = int(sub["IsStop"].sum())
    wins = int(sub["IsWin"].sum())
    net = float(sub["NetPnL_True"].sum())
    gp = float(sub.loc[sub["NetPnL_True"] > 0, "NetPnL_True"].sum())
    gl = float(-sub.loc[sub["NetPnL_True"] < 0, "NetPnL_True"].sum())
    pf = gp / gl if gl > 0 else np.inf
    cdd_u, cdd_p = closed_max_dd_closetime(sub)
    fdd_u, fdd_p = event_driven_overlap_dd(sub)
    return {
        "N": n,
        "Wins": wins,
        "WinRate_Pct": round(100.0 * wins / n, 2),
        "Step4Plus": s4,
        "Step4Plus_Pct": round(100.0 * s4 / n, 2),
        "Step5": s5,
        "Step5_Pct": round(100.0 * s5 / n, 2),
        "Stops": st,
        "StopRate_Pct": round(100.0 * st / n, 2),
        "NetPnL_USD": round(net, 2),
        "GrossProfit_USD": round(gp, 2),
        "GrossLoss_USD": round(gl, 2),
        "PF": round(pf, 3),
        "AvgWin_USD": round(gp / max(wins, 1), 2),
        "CloseTime_MaxDD_USD": round(cdd_u, 2),
        "Overlap_FloatingDD_USD": round(fdd_u, 2),
        "Med_FillPrice": round(float(sub["FillPrice"].median()), 2),
        "Med_D_USD": round(float(sub["D"].median()), 3),
        "Med_D_bps": round(float(sub["D_bps"].median()), 2),
        "Med_Spread_over_D": round(float(sub["Spread_over_D"].median()), 3),
        "Med_MAE_USD": round(float(sub["MAEMoney"].median()), 2),
        "P95_MAE_USD": round(float(sub["MAEMoney"].quantile(0.95)), 2),
        "Med_Underwater_Min": round(float(sub["UnderwaterMin"].median()), 2),
    }


def run_baseline_and_risk_forensics(df: pd.DataFrame, meta: dict, out_dir: pathlib.Path) -> dict:
    out_dir.mkdir(parents=True, exist_ok=True)

    # 1) Baseline Breakdown: Overall, Yearly, Side, Session, PriceRegime, MaxStep, PeriodSplit
    rows = []
    rows.append({"EvidenceTier": "TIER1_REAL_BACKTEST", "GroupType": "Overall", "Group": "ALL_6341_Setups", **_agg_metrics(df)})
    rows.append({"EvidenceTier": "TIER1_REAL_BACKTEST", "GroupType": "Overall", "Group": "Finalized_6340_ExclEOT", **_agg_metrics(df[df["IsCensored"] == 0])})
    for col, gtype in [
        ("Year", "By_Year"),
        ("PeriodSplit", "By_PeriodSplit"),
        ("Direction", "By_Side"),
        ("Session", "By_Session"),
        ("PriceRegime", "By_GoldPriceRegime"),
        ("MaxStep", "By_MaxStep"),
    ]:
        for val, sub in df.groupby(col, sort=True):
            rows.append({"EvidenceTier": "TIER1_REAL_BACKTEST", "GroupType": gtype, "Group": str(val), **_agg_metrics(sub)})
    base_df = pd.DataFrame(rows)
    base_df.to_csv(out_dir / "01_baseline_6341_reconciliation.csv", index=False)

    # 2) Complete 105-Stop Forensic Table + Post-$300 Virtual Loss (FAM_R36B_FIX2)
    stops = df[df["IsStop"] == 1].copy().sort_values("SetupID")
    stop_cols = [
        "SetupID", "Step1FillTime", "CloseTime", "Year", "Direction", "Session", "FillPrice",
        "MaxStep", "D", "D_bps", "SpreadUSD", "Spread_over_D", "D_over_M1_ATR", "D_over_M5_ATR", "D_over_H1_ATR",
        "NetPnL_True", "MFEMoney", "MAEMoney", "MaxDDMoney", "DurationMin", "UnderwaterMin", "LongestUnderwaterMin",
        "MinAccountMarginLevelPct", "TrendAgainstCount", "DI_AgainstCount", "Gann_Against_Count",
        "M1_ADX", "M5_ADX", "M15_ADX", "M30_ADX", "H1_ADX", "H4_ADX",
        "M15_DI_Signed", "M30_DI_Signed", "H1_DI_Signed", "M5_EMA200Dist_Signed", "H1_EMA200Dist_Signed",
        "M1_ATRRegime", "M1_BB_Width_ATR", "M5_BB_Width_ATR", "RSIDivStrength", "PriceDivStrength",
        "DivSpan", "DivergenceAngle", "RSILag3", "QualityScore", "LineClearPass", "PromP3ATR14",
        "TheoreticalLossAtStep3Fill_USD", "TheoreticalLossAtStep5Fill_USD",
        "R36B_Status", "R36B_InitialStep", "R36B_FinalStep", "R36B_Samples",
        "R36B_MinGross", "R36B_MaxGross", "R36B_LastGross", "R36B_TotalVolume",
        "R36B_BalanceAtCapture", "R36B_EquityAtCapture", "R36B_MarginAtCapture",
        "PostStopVirtualDurHours", "StopScreenshotPath",
    ]
    stop_cols = [c for c in stop_cols if c in stops.columns]
    stops_out = stops[stop_cols].copy()
    stops_out["EvidenceTier"] = "TIER1_REAL_BACKTEST_WITH_MT5_R36B_VIRTUAL_TRACK"
    stops_out.to_csv(out_dir / "02_stops_105_complete_forensics.csv", index=False)

    # 3) Task 6: MAE / MFE / Underwater / Margin / Post-$300 Virtual Loss Summary & Account Survival Curve
    risk_rows = []
    for label, sub in [
        ("ALL_6341", df),
        ("TP_Winners_6235", df[df["IsWin"] == 1]),
        ("Step1_Only_2584", df[df["MaxStep"] == 1]),
        ("Step2_1972", df[df["MaxStep"] == 2]),
        ("Step3_1060", df[df["MaxStep"] == 3]),
        ("Step4_ExclStop", df[(df["MaxStep"] == 4) & (df["IsStop"] == 0)]),
        ("Step5_ExclStop", df[(df["MaxStep"] == 5) & (df["IsStop"] == 0)]),
        ("Stops_All_105", stops),
        ("Stops_Early_S1_S3", stops[stops["MaxStep"] <= 3]),
        ("Stops_Deep_S4_S5", stops[stops["MaxStep"] >= 4]),
    ]:
        risk_rows.append({
            "EvidenceTier": "TIER1_REAL_BACKTEST",
            "Cohort": label,
            "N": len(sub),
            "MAE_Median_USD": round(float(sub["MAEMoney"].median()), 2),
            "MAE_Mean_USD": round(float(sub["MAEMoney"].mean()), 2),
            "MAE_P90_USD": round(float(sub["MAEMoney"].quantile(0.90)), 2),
            "MAE_Max_USD": round(float(sub["MAEMoney"].max()), 2),
            "MFE_Median_USD": round(float(sub["MFEMoney"].median()), 2),
            "MFE_Mean_USD": round(float(sub["MFEMoney"].mean()), 2),
            "MaxDD_Median_USD": round(float(sub["MaxDDMoney"].median()), 2),
            "Duration_Median_Min": round(float(sub["DurationMin"].median()), 2),
            "Duration_P90_Min": round(float(sub["DurationMin"].quantile(0.90)), 2),
            "Underwater_Median_Min": round(float(sub["UnderwaterMin"].median()), 2),
            "Underwater_P90_Min": round(float(sub["UnderwaterMin"].quantile(0.90)), 2),
            "Underwater_Max_Hours": round(float(sub["UnderwaterMin"].max()) / 60.0, 2),
            "MinMarginLevelPct_P10": round(float(sub["MinAccountMarginLevelPct"].quantile(0.10)), 1),
            "MinMarginLevelPct_Min": round(float(sub["MinAccountMarginLevelPct"].min()), 1),
        })
    risk_df = pd.DataFrame(risk_rows)
    risk_df.to_csv(out_dir / "03_mae_mfe_underwater_margin.csv", index=False)

    # Post-$300 Virtual Loss & Hypothetical Account-Survival Table (Task 6 — explicitly Tier 1 R36B + Tier 3 Survival Sim!)
    min_g = pd.to_numeric(stops["R36B_MinGross"], errors="coerce")
    tot_gross_tp_all = float(df.loc[df["IsWin"] == 1, "NetPnL_True"].sum())
    surv_rows = []
    for acct_usd in [1000, 2500, 5000, 10000, 25000, 50000, 100000]:
        # Margin call threshold approx: losing >= 80% of account equity on a single unstopped setup
        breach_80 = int((min_g <= -0.80 * acct_usd).sum())
        breach_100 = int((min_g <= -1.00 * acct_usd).sum())
        # Also compute how many of the 105 stops exceed -acct_usd/2
        breach_50 = int((min_g <= -0.50 * acct_usd).sum())
        surv_rows.append({
            "EvidenceTier": "TIER3_HYPOTHETICAL_SIMULATION_FROM_MT5_R36B",
            "AccountSize_USD": acct_usd,
            "SingleSetup_DD_ge_50pct_Count": breach_50,
            "SingleSetup_MarginCall_80pct_Count": breach_80,
            "SingleSetup_TotalBlowup_100pct_Count": breach_100,
            "Survived_All_105_Without300Stop": "YES" if breach_80 == 0 else "NO",
            "WorstSingleVirtualDD_PctOfAcct": round(100.0 * abs(float(min_g.min())) / acct_usd, 1),
            "P90_VirtualDD_PctOfAcct": round(100.0 * abs(float(min_g.quantile(0.10))) / acct_usd, 1),
            "Median_VirtualDD_PctOfAcct": round(100.0 * abs(float(min_g.median())) / acct_usd, 1),
            "Total_TP_GrossProfit_6235_USD": round(tot_gross_tp_all, 2),
        })
    surv_df = pd.DataFrame(surv_rows)
    surv_df.to_csv(out_dir / "03b_post_stop_virtual_loss_and_margin_survival.csv", index=False)

    # 4) Task 7: Normalized D Research (D_USD, D_bps, Spread/D, D/M1_ATR, D/M5_ATR, D/H1_ATR across Full, 2014-2024, 2025-2026)
    d_rows = []
    specs = [
        ("D_USD", "D", [0, 0.5, 0.75, 1.0, 1.5, 2.0, 3.0, 5.0, 100.0],
         ["<0.50", "[0.50,0.75)", "[0.75,1.00)", "[1.00,1.50)", "[1.50,2.00)", "[2.00,3.00)", "[3.00,5.00)", ">=5.00"]),
        ("D_bps (D/Price*10000)", "D_bps", [0, 3.5, 5.0, 6.5, 8.5, 11.0, 15.0, 22.0, 500.0],
         ["<3.5", "[3.5,5.0)", "[5.0,6.5)", "[6.5,8.5)", "[8.5,11.0)", "[11.0,15.0)", "[15.0,22.0)", ">=22.0"]),
        ("Spread_over_D", "Spread_over_D", [0, 0.12, 0.20, 0.30, 0.42, 0.60, 100.0],
         ["<0.12", "[0.12,0.20)", "[0.20,0.30)", "[0.30,0.42)", "[0.42,0.60)", ">=0.60"]),
        ("D_over_M1_ATR", "D_over_M1_ATR", [0, 2.0, 2.5, 3.0, 3.5, 4.5, 100.0],
         ["<2.0", "[2.0,2.5)", "[2.5,3.0)", "[3.0,3.5)", "[3.5,4.5)", ">=4.5"]),
        ("D_over_M5_ATR", "D_over_M5_ATR", [0, 0.6, 0.85, 1.1, 1.4, 1.8, 100.0],
         ["<0.60", "[0.60,0.85)", "[0.85,1.10)", "[1.10,1.40)", "[1.40,1.80)", ">=1.80"]),
        ("D_over_H1_ATR", "D_over_H1_ATR", [0, 0.15, 0.22, 0.30, 0.42, 0.60, 100.0],
         ["<0.15", "[0.15,0.22)", "[0.22,0.30)", "[0.30,0.42)", "[0.42,0.60)", ">=0.60"]),
    ]
    for period_lbl, psub in [
        ("Full_2014_2026", df),
        ("Era1_2014_2019", df[df["Year"] <= 2019]),
        ("Era2_2020_2024", df[(df["Year"] >= 2020) & (df["Year"] <= 2024)]),
        ("Era3_2025_2026", df[df["Year"] >= 2025]),
    ]:
        for metric_name, col, bins, labels in specs:
            binned = pd.cut(psub[col], bins=bins, labels=labels, right=False)
            for b in labels:
                sub = psub[binned == b]
                if len(sub) == 0:
                    continue
                m = _agg_metrics(sub)
                d_rows.append({
                    "EvidenceTier": "TIER2_HISTORICAL_SUBSET_BINNING",
                    "Period": period_lbl,
                    "Metric": metric_name,
                    "Bin": b,
                    "Share_Pct": round(100.0 * len(sub) / len(psub), 2),
                    **m,
                })
    d_df = pd.DataFrame(d_rows)
    d_df.to_csv(out_dir / "04_normalized_d_research.csv", index=False)

    return {"base": base_df, "stops": stops_out, "risk": risk_df, "surv": surv_df, "norm_d": d_df}


if __name__ == "__main__":
    import sys
    sys.path.insert(0, str(pathlib.Path(__file__).parent))
    from r00_common_loader import build_or_load_master

    data_root = pathlib.Path("/tmp/fam_new_backtest/extracted/Files")
    cache_dir = pathlib.Path("/tmp/fam_final_research_build/cache")
    out_dir = pathlib.Path("/tmp/fam_final_research_build/results")
    df, meta = build_or_load_master(data_root, cache_dir)
    print("META:", meta)
    res = run_baseline_and_risk_forensics(df, meta, out_dir)
    print("\n=== STOPS BY MAXSTEP ===")
    print(res["stops"]["MaxStep"].value_counts().sort_index().to_string())
    print("\n=== POST-$300 VIRTUAL LOSS (R36B) SUMMARY ===")
    r36 = res["stops"]["R36B_MinGross"]
    print(f"N={len(r36)} | Recovered={int((res['stops']['R36B_Status']=='MODEL_TARGET_HIT').sum())}/105 | "
          f"NotRecovered={int((res['stops']['R36B_Status']!='MODEL_TARGET_HIT').sum())}/105 | "
          f"Med=${r36.median():.2f} | Mean=${r36.mean():.2f} | P10=${r36.quantile(0.10):.2f} | Worst=${r36.min():.2f}")
    print("\n=== NORMALIZED D_bps (FULL 2014-2026) ===")
    nd = res["norm_d"]
    print(nd[(nd["Period"]=="Full_2014_2026") & (nd["Metric"]=="D_bps (D/Price*10000)")][
        ["Bin","N","Share_Pct","Step4Plus_Pct","Step5_Pct","StopRate_Pct","NetPnL_USD","PF"]
    ].to_string(index=False))
    print("\n=== NORMALIZED D_bps (2025-2026 PARABOLIC ERA!) ===")
    print(nd[(nd["Period"]=="Era3_2025_2026") & (nd["Metric"]=="D_bps (D/Price*10000)")][
        ["Bin","N","Share_Pct","Step4Plus_Pct","Step5_Pct","StopRate_Pct","NetPnL_USD","PF"]
    ].to_string(index=False))
    print("\n=== NORMALIZED Spread/D (FULL 2014-2026) ===")
    print(nd[(nd["Period"]=="Full_2014_2026") & (nd["Metric"]=="Spread_over_D")][
        ["Bin","N","Share_Pct","Step4Plus_Pct","Step5_Pct","StopRate_Pct","NetPnL_USD","PF"]
    ].to_string(index=False))
