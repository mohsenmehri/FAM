#!/usr/bin/env python3
"""
FAM Phase 5.0-Fix1 T01_RSI_30 (New3) Independent Adversarial Audit — Script 03:
Three-way Annual (2014..2026 + 2026 Pre/Post), 152-Month, 6-Era, Step-Level, and
2026 Concentration / ATR-Scaling / Top-Win Fragility Forensics (T00 vs T02 vs T01).
"""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path("/home/user/FAM")
OUT = ROOT / "FAM_Phase_5_0_Fix1_T01_Audit" / "results"
WORK = Path("/tmp/fam_t01_audit")
DIRS = {
    "T00": WORK / "t00_extracted" / "Files",
    "T02": WORK / "t02_extracted" / "Files",
    "T01": WORK / "t01_extracted" / "Files",
}


def load_completed(d: Path) -> pd.DataFrame:
    lbl = pd.read_csv(d / "RX_XAUUSD_RX_1388707200_XAUUSD_Labels.csv", low_memory=False)
    feat = pd.read_csv(
        d / "RX_XAUUSD_RX_1388707200_XAUUSD_Features.csv",
        usecols=["SetupID", "SignalTime", "Direction", "FillPrice", "M1_ATR", "ATRDistance"],
        low_memory=False,
    )
    df = lbl.merge(feat, on="SetupID")
    df["OpenDT"] = pd.to_datetime(df["SignalTime"], format="%Y.%m.%d %H:%M:%S")
    df["Year"] = df["OpenDT"].dt.year
    df["YM"] = df["OpenDT"].dt.strftime("%Y-%m")
    return df[df["FinalEvent"] != "EOT_OPEN"].copy()


def stats_block(df: pd.DataFrame, prefix: str) -> dict:
    n = len(df)
    st = int((df["FinalEvent"] == "STOP").sum())
    tp = int((df["FinalEvent"] == "TP").sum())
    gp = float(df.loc[df["FinalProfit"] > 0, "FinalProfit"].sum())
    gl = float(-df.loc[df["FinalProfit"] < 0, "FinalProfit"].sum())
    net = float(df["FinalProfit"].sum())
    pf = gp / gl if gl > 0 else (float("inf") if gp > 0 else 0.0)
    aw = float(df.loc[df["FinalEvent"] == "TP", "FinalProfit"].mean()) if tp else 0.0
    al = float(df.loc[df["FinalEvent"] == "STOP", "FinalProfit"].mean()) if st else -300.0
    sr = (st / n * 100.0) if n else 0.0
    be = (aw / (aw + abs(al)) * 100.0) if aw > 0 else 0.0
    return {
        f"{prefix}_Setups": n,
        f"{prefix}_Stops": st,
        f"{prefix}_StopRate_Pct": round(sr, 4),
        f"{prefix}_Breakeven_SR_Pct": round(be, 4),
        f"{prefix}_AvgWin": round(aw, 4),
        f"{prefix}_NetPnL": round(net, 2),
        f"{prefix}_PF": round(pf, 4) if np.isfinite(pf) else 999.0,
        f"{prefix}_AvgATR_M1": round(float(df["M1_ATR"].mean()), 4) if n else 0.0,
        f"{prefix}_AvgPrice": round(float(df["FillPrice"].mean()), 2) if n else 0.0,
    }


def main() -> None:
    dfs = {k: load_completed(v) for k, v in DIRS.items()}
    cut = pd.Timestamp("2026-02-02 23:59:59")

    # 1. Annual comparison (2014..2026 + 2026_Pre + 2026_Post)
    ann_rows = []
    cum = {"T00": 0.0, "T02": 0.0, "T01": 0.0}
    for yr in range(2014, 2027):
        row = {"Period": str(yr)}
        for tag in ("T00", "T02", "T01"):
            sub = dfs[tag][dfs[tag]["Year"] == yr]
            b = stats_block(sub, tag)
            cum[tag] = round(cum[tag] + b[f"{tag}_NetPnL"], 2)
            b[f"{tag}_CumPnL"] = cum[tag]
            row.update(b)
        ann_rows.append(row)

    for lbl_p, cond_fn in [
        ("2026_Pre_0101_0202", lambda d: (d["Year"] == 2026) & (d["OpenDT"] <= cut)),
        ("2026_Post_0203_0820", lambda d: d["OpenDT"] > cut),
        ("Ex2026_2014_2025", lambda d: d["Year"] <= 2025),
    ]:
        row = {"Period": lbl_p}
        for tag in ("T00", "T02", "T01"):
            b = stats_block(dfs[tag][cond_fn(dfs[tag])], tag)
            b[f"{tag}_CumPnL"] = np.nan
            row.update(b)
        ann_rows.append(row)

    ann_df = pd.DataFrame(ann_rows)
    ann_df.to_csv(OUT / "03_annual_threeway_t00_t02_t01.csv", index=False)

    # 2. Monthly 152-month comparison
    all_yms = sorted(set(dfs["T00"]["YM"]) | set(dfs["T02"]["YM"]) | set(dfs["T01"]["YM"]))
    m_rows = []
    mcum = {"T00": 0.0, "T02": 0.0, "T01": 0.0}
    for ym in all_yms:
        row = {"YM": ym}
        for tag in ("T00", "T02", "T01"):
            sub = dfs[tag][dfs[tag]["YM"] == ym]
            b = stats_block(sub, tag)
            mcum[tag] = round(mcum[tag] + b[f"{tag}_NetPnL"], 2)
            b[f"{tag}_CumPnL"] = mcum[tag]
            row.update(b)
        m_rows.append(row)
    m_df = pd.DataFrame(m_rows)
    m_df.to_csv(OUT / "03_monthly_152m_threeway_t00_t02_t01.csv", index=False)

    # 3. Six-Era Regime Decomposition
    eras = [
        ("2014-2017_LowVol_PreOOS", lambda d: (d["Year"] >= 2014) & (d["Year"] <= 2017)),
        ("2018-2019_LowVol_OOS", lambda d: (d["Year"] >= 2018) & (d["Year"] <= 2019)),
        ("2020-2023_MidVol_COVID_Rate", lambda d: (d["Year"] >= 2020) & (d["Year"] <= 2023)),
        ("2024_GoldBreakout", lambda d: d["Year"] == 2024),
        ("2025_HighVol_Rally", lambda d: d["Year"] == 2025),
        ("2026_Pre_0101_0202", lambda d: (d["Year"] == 2026) & (d["OpenDT"] <= cut)),
        ("2026_Post_0203_0820", lambda d: d["OpenDT"] > cut),
    ]
    era_rows = []
    for ename, fn in eras:
        row = {"Era": ename}
        for tag in ("T00", "T02", "T01"):
            row.update(stats_block(dfs[tag][fn(dfs[tag])], tag))
        era_rows.append(row)
    era_df = pd.DataFrame(era_rows)
    era_df.to_csv(OUT / "03_era_regime_threeway.csv", index=False)

    # 4. Step-level Pre vs Post decomposition for T01
    step_rows = []
    for tag in ("T00", "T02", "T01"):
        for wname, fn in [("PRE_2026_02_02", lambda d: d["OpenDT"] <= cut), ("POST_2026_02_02", lambda d: d["OpenDT"] > cut)]:
            sub = dfs[tag][fn(dfs[tag])]
            for ms in range(1, 6):
                s = sub[sub["MaxStep"] == ms]
                tp = s[s["FinalEvent"] == "TP"]
                st = s[s["FinalEvent"] == "STOP"]
                step_rows.append({
                    "Run": tag, "Window": wname, "MaxStep": ms,
                    "TotalSetups": len(s), "TP_Count": len(tp), "Stop_Count": len(st),
                    "StopRate_Pct": round(len(st) / len(s) * 100.0, 2) if len(s) else 0.0,
                    "TP_AvgWin_USD": round(float(tp["FinalProfit"].mean()), 3) if len(tp) else 0.0,
                    "TP_Sum_USD": round(float(tp["FinalProfit"].sum()), 2),
                    "Stop_Sum_USD": round(float(st["FinalProfit"].sum()), 2),
                    "NetPnL_USD": round(float(s["FinalProfit"].sum()), 2),
                })
    pd.DataFrame(step_rows).to_csv(OUT / "03_step_level_pre_vs_post_threeway.csv", index=False)

    # 5. Concentration & Fragility Forensics for T01 vs T02
    yr13 = ann_df.iloc[:13]
    t01 = dfs["T01"]
    t01_pre = t01[t01["OpenDT"] <= cut]
    t01_post = t01[t01["OpenDT"] > cut]
    t01_ex26 = t01[t01["Year"] <= 2025]
    t01_wins_all = t01[t01["FinalEvent"] == "TP"]["FinalProfit"].sort_values(ascending=False)
    t01_wins_post = t01_post[t01_post["FinalEvent"] == "TP"]["FinalProfit"].sort_values(ascending=False)

    # Counterfactual: T01 Post-2026 if AvgWin stayed at Pre-2026 AvgWin
    pre_aw = float(t01_pre.loc[t01_pre["FinalEvent"] == "TP", "FinalProfit"].mean())
    post_tp_n = int((t01_post["FinalEvent"] == "TP").sum())
    post_st_sum = float(t01_post.loc[t01_post["FinalEvent"] == "STOP", "FinalProfit"].sum())
    cf_post_at_pre_aw = round(post_tp_n * pre_aw + post_st_sum, 2)

    conc = {
        "T01_Positive_Years_of_13": int((yr13["T01_NetPnL"] > 0).sum()),
        "T02_Positive_Years_of_13": int((yr13["T02_NetPnL"] > 0).sum()),
        "T00_Positive_Years_of_13": int((yr13["T00_NetPnL"] > 0).sum()),
        "T01_Full_Completed_NetPnL": round(float(t01["FinalProfit"].sum()), 2),
        "T01_Ex2026_2014_2025_NetPnL": round(float(t01_ex26["FinalProfit"].sum()), 2),
        "T01_Pre_0202_NetPnL": round(float(t01_pre["FinalProfit"].sum()), 2),
        "T01_Post_0202_NetPnL": round(float(t01_post["FinalProfit"].sum()), 2),
        "T01_Post_Share_of_Total_Profit_Pct": round(float(t01_post["FinalProfit"].sum()) / float(t01["FinalProfit"].sum()) * 100.0, 2),
        "T01_Post_Share_of_Trades_Pct": round(len(t01_post) / len(t01) * 100.0, 2),
        "T01_All2026_Share_of_Total_Profit_Pct": round(float(t01[t01["Year"] == 2026]["FinalProfit"].sum()) / float(t01["FinalProfit"].sum()) * 100.0, 2),
        "T01_Annual_Corr_AvgATR_vs_AvgWin": round(float(np.corrcoef(yr13["T01_AvgATR_M1"], yr13["T01_AvgWin"])[0, 1]), 4),
        "T01_Pre_AvgWin": round(pre_aw, 4),
        "T01_Post_AvgWin": round(float(t01_post.loc[t01_post["FinalEvent"] == "TP", "FinalProfit"].mean()), 4),
        "T01_AvgWin_Multiplier_Post_vs_Pre": round(float(t01_post.loc[t01_post["FinalEvent"] == "TP", "FinalProfit"].mean()) / pre_aw, 3),
        "T01_Post_Counterfactual_At_Pre_AvgWin_USD": cf_post_at_pre_aw,
        "T01_Full_Ex_Top5_Wins_USD": round(float(t01["FinalProfit"].sum() - t01_wins_all.head(5).sum()), 2),
        "T01_Full_Ex_Top10_Wins_USD": round(float(t01["FinalProfit"].sum() - t01_wins_all.head(10).sum()), 2),
        "T01_Full_Ex_Top20_Wins_USD": round(float(t01["FinalProfit"].sum() - t01_wins_all.head(20).sum()), 2),
        "T01_Post_Top10_Wins_Sum_USD": round(float(t01_wins_post.head(10).sum()), 2),
        "T01_Post_Ex_Top10_Wins_USD": round(float(t01_post["FinalProfit"].sum() - t01_wins_post.head(10).sum()), 2),
        "T01_2026_Monthly_Breakdown": m_df[m_df["YM"].str.startswith("2026")][["YM", "T00_Stops", "T00_NetPnL", "T02_Stops", "T02_NetPnL", "T01_Setups", "T01_Stops", "T01_NetPnL"]].to_dict(orient="records"),
    }
    (OUT / "03_2026_concentration_and_fragility_t01.json").write_text(json.dumps(conc, indent=2), encoding="utf-8")

    print("=== ANNUAL THREE-WAY COMPARISON (T00 vs T02 vs T01) ===")
    print(ann_df[["Period", "T00_Stops", "T00_NetPnL", "T02_Stops", "T02_NetPnL", "T01_Setups", "T01_Stops", "T01_StopRate_Pct", "T01_AvgWin", "T01_NetPnL", "T01_CumPnL", "T01_PF"]].to_string(index=False))
    print("\n=== T01 CONCENTRATION & FRAGILITY ===")
    print(json.dumps(conc, indent=2))


if __name__ == "__main__":
    main()
