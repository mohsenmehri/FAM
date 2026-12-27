#!/usr/bin/env python3
"""
Stage 10 — Script 05: Export Final Top-5 Candidates Table & Annual 2014-2026 Stability Audit
============================================================================================
Produces:
  - results/05_final_top5_candidates_for_real_mt5.csv
  - results/05_top5_annual_stability_2014_2026.csv
"""

import csv
import gzip
import importlib.util
import json
import math
from pathlib import Path
from typing import Dict, List, Optional

REPO_ROOT = Path(__file__).resolve().parents[2]
OUT_DIR = REPO_ROOT / "FAM_Stage10_Advanced_Adaptive_Filter_Discovery" / "results"
CACHE_PATH = Path("/tmp/stage10_master_cache.json.gz")

S03_PATH = REPO_ROOT / "FAM_Stage10_Advanced_Adaptive_Filter_Discovery" / "scripts" / "03_stage10_candidate_design_and_multicriteria_ranking.py"
_spec = importlib.util.spec_from_file_location("s10_s03", S03_PATH)
s03 = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(s03)

TOP5_META = [
    (
        1,
        "T80_B2_HC4PM30_Plus_SoftEMA20_Gann2",
        "Tier2_84pct_ParetoChampion",
        "Best overall Multi-Criteria Score (83.7) & #1 CSCV Sharpe rank (343/924); only candidate with strictly positive 6m bootstrap 95% CI vs HB5; uses only Stage-7 pre-registered thresholds.",
        "(D_bps<=26) && ((RSI_M5_Slope5<=-1.3185 && (HC1_core || (M15_Ag<=38 && M30_Slp<=0.50 && EMA24<=20) || (M15_Ag<=30 && M30_Slp<=1.20 && EMA24<=20))) || (-1.3185<RSI_M5_Slope5<=-0.80 && HB_core && EMA24<=20 && Gann_HTF4>=2))",
    ),
    (
        2,
        "T90_C2_HC4PM30_Plus_SoftEMA21_Gann1",
        "Tier3_89pct_BalancedFlagship",
        "High-retention flagship (88.7% of R0 wins) with only 5 stops (0.29%), PF 3.51, DD $394, 0 >=$10k R36; sits in center of flat 6-integer EMA 16..21 plateau.",
        "(D_bps<=26) && ((RSI_M5_Slope5<=-1.3185 && (HC1_core || (M15_Ag<=38 && M30_Slp<=0.50 && EMA24<=20) || (M15_Ag<=30 && M30_Slp<=1.20 && EMA24<=20))) || (-1.3185<RSI_M5_Slope5<=-0.80 && HB_core && EMA24<=21 && Gann_HTF4>=1))",
    ),
    (
        3,
        "T80_B9_HC4PM30_NoSteamP_Plus_SoftEMA20_Gann1",
        "Tier1_2_76pct_FreedSlotProof",
        "Ultra-safe defender blocking 2/2 (100%) observed Freed-Slot stops (1861 & 3444), only 4 stops (0.27%), 1 R36>=$900, 0 R36>=$10k, S4=8.65%.",
        "(D_bps<=26) && ((RSI_M5_Slope5<=-1.3185 && (HC1_core || ExhEMA20 || MildSlp30_EMA20) && !(EMA24>=23 && H4_ADX_Ag>=20 && E200>=3)) || (-1.3185<RSI_M5_Slope5<=-0.80 && HB_core && EMA24<=20 && Gann_HTF4>=1))",
    ),
    (
        4,
        "T100_D6_HB5_NoFS_Plus_Soft_NotFS_With_Mild30",
        "Tier4_105pct_PureSteamVetoExpansion",
        "Surpasses R0 wins (+88 wins, 104.6% of R0) using zero new M5_EMA200 indicators; Nested WF OOS/Oracle=1.000 (7/9 fold stability), 0 >=$10k R36, -62.5% stops vs R0.",
        "(D_bps<=26) && ((RSI_M5_Slope5<=-1.3185 && (HB_core || MildSlp30_EMA20) && !(M15_Ag>30 && FullStack)) || (-1.3185<RSI_M5_Slope5<=-0.80 && HB_core && !FullStack))  [FullStack: EMA24>=22 && E200==4 && Gann_HTF4==0]",
    ),
    (
        5,
        "T100_D8_SoftAll_Minus_FullStack_And_M15gt30_E22",
        "Tier4_101pct_MaxNetExpansion_M5Ablation",
        "Highest Net (+$4,890, PF 3.03, 7 stops, 101.3% R0 wins) adding broad M5_AgainstEMA200<=5.0 plateau (stable 2.5..6.0) inside EMA24>=22 RelaxBand; paired ablation test against #4 in real MT5.",
        "(D_bps<=26) && ((RSI_M5_Slope5<=-1.3185 && (HB_core || MildSlp30_EMA20) && !(M15_Ag>30 && FullStack)) || (-1.3185<RSI_M5_Slope5<=-0.80 && HB_core && !(EMA24>=22 && (Gann_HTF4==0 || M5_AgEMA200_ATR>5.0))))",
    ),
]


def read_csv(path: Path) -> List[dict]:
    with path.open("r", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def write_csv(path: Path, rows: List[dict], fieldnames: Optional[List[str]] = None) -> None:
    if not rows:
        return
    if fieldnames is None:
        fieldnames = list(rows[0].keys())
    with path.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=fieldnames, extrasaction="ignore")
        w.writeheader()
        for r in rows:
            clean = {}
            for k in fieldnames:
                v = r.get(k, "")
                if v is None:
                    clean[k] = ""
                elif isinstance(v, float):
                    clean[k] = "" if not math.isfinite(v) else f"{v:.8g}"
                else:
                    clean[k] = v
            w.writerow(clean)


def main() -> None:
    cand_rows = {r["CandidateID"]: r for r in read_csv(OUT_DIR / "03_stage10_all_candidates_multicriteria_table.csv")}
    mt_rows = {(r["Reference"], r["CandidateID"]): r for r in read_csv(OUT_DIR / "04_overfitting_cscv_pbo_and_multiple_testing.csv")}
    boot_rows = {
        (r["CandidateID"], r["ReferenceID"], int(r["BlockMonths"]), r["Metric"]): r
        for r in read_csv(OUT_DIR / "04_paired_block_bootstrap_top_candidates.csv")
    }

    out_top5 = []
    for rank, cid, role, rationale, mql_expr in TOP5_META:
        cr = cand_rows[cid]
        m_r0 = mt_rows[("REF_R0_CONTROL", cid)]
        m_hb = mt_rows[("REF_HB5", cid)]
        m_sf = mt_rows[("REF_HB5_T01_SOFT", cid)]
        b_r0 = boot_rows[(cid, "REF_R0_CONTROL", 6, "Net_USD")]
        b_hb = boot_rows[(cid, "REF_HB5", 6, "Net_USD")]
        b_sf = boot_rows[(cid, "REF_HB5_T01_SOFT", 6, "Net_USD")]
        out_top5.append({
            "Rank": rank,
            "CandidateID": cid,
            "SelectionRole": role,
            "TargetTier": cr["TargetTier"],
            "NumParams": cr["NumParams"],
            "EvalScope": "HISTORICAL_OBSERVED_SUBSET_REQUIRES_REAL_MT5_CONFIRMATION",
            "HoldoutStatus": "SEEN_HISTORY_2014_2026_NOT_UNTOUCHED_HOLDOUT",
            "Unobs_FilterSpace_BlindSpot": cr["Unobs_FilterSpace_BlindSpot"],
            "Completed": cr["Completed"],
            "ProfitWins": cr["ProfitWins"],
            "Wins_PctOf_R0": cr["Wins_PctOf_R0"],
            "Stops": cr["Stops"],
            "StopPct": cr["StopPct"],
            "S4Pct": cr["S4Pct"],
            "S5Pct": cr["S5Pct"],
            "P_S5_given_S4": cr["P_S5_given_S4"],
            "P_STOP_given_S4": cr["P_STOP_given_S4"],
            "MAED_Med": cr["MAED_Med"],
            "MAED_Mean": cr["MAED_Mean"],
            "MAE_GE6D_Pct": cr["MAE_GE6D_Pct"],
            "MAE_GE11D_Pct": cr["MAE_GE11D_Pct"],
            "RealizedNet_USD": cr["RealizedNet_USD"],
            "PF": cr["PF"],
            "RealizedBalDD_USD": cr["RealizedBalDD_USD"],
            "R36_GE900": cr["R36_GE900"],
            "R36_GE10000": cr["R36_GE10000"],
            "R36_WorstGrossLoss_USD": cr["R36_WorstGrossLoss_USD"],
            "FreedSlot_Stops_Admitted": cr["FreedSlot_Stops_Admitted"],
            "Early14_20_Net": cr["Early14_20_Net"],
            "Late21_26_Net": cr["Late21_26_Net"],
            "PositiveYears_of_13": cr["PositiveYears_of_13"],
            "WorstYear": cr["WorstYear"],
            "WorstYear_Net_USD": cr["WorstYear_Net_USD"],
            "MultiCriteria_Score": cr["MultiCriteria_Score"],
            "vsR0_dNet_6mBoot_CI95": f"{float(b_r0['ObservedDelta']):+.1f} [{float(b_r0['CI95_Lo']):+.1f}, {float(b_r0['CI95_Hi']):+.1f}]",
            "vsR0_BH_q": m_r0["BH_FDR_q_35cands"],
            "vsR0_White_MaxT_p": m_r0["White_MaxT_FWER_p_35cands"],
            "vsHB5_dNet_6mBoot_CI95": f"{float(b_hb['ObservedDelta']):+.1f} [{float(b_hb['CI95_Lo']):+.1f}, {float(b_hb['CI95_Hi']):+.1f}]",
            "vsHB5_BH_q": m_hb["BH_FDR_q_35cands"],
            "vsSOFT_dNet_6mBoot_CI95": f"{float(b_sf['ObservedDelta']):+.1f} [{float(b_sf['CI95_Lo']):+.1f}, {float(b_sf['CI95_Hi']):+.1f}]",
            "vsSOFT_BH_q": m_sf["BH_FDR_q_35cands"],
            "Rationale": rationale,
            "MQL5_PreEntry_BooleanSpec": mql_expr,
        })
    write_csv(OUT_DIR / "05_final_top5_candidates_for_real_mt5.csv", out_top5)

    # Annual 2014-2026 audit for Top 5 + 5 Stage-7 benchmarks
    with gzip.open(CACHE_PATH, "rt", encoding="utf-8") as gz:
        cache = json.load(gz)
    features = {int(k): v for k, v in cache["features"].items()}
    observed = {int(k): v for k, v in cache["observed"].items()}
    pool_core = [
        r for r in observed.values()
        if r["Complete"] == 1 and r["Cohort"] != "FREED_SLOT_FROM_R0_BYPASS"
    ]
    cat_map = {c["CandidateID"]: c["Fn"] for c in s03.build_candidate_catalog()}

    annual_ids = [
        "REF_R0_CONTROL", "REF_HC4", "REF_HC6_STEAM", "REF_HB5", "REF_HB5_T01_SOFT",
        *[x[1] for x in TOP5_META],
    ]
    ann_rows = []
    for cid in annual_ids:
        fn = cat_map[cid]
        for y in range(2014, 2027):
            sub = [r for r in pool_core if r["Year"] == y and fn(features[r["SignalID"]])]
            n = len(sub)
            w = sum(r["Win"] for r in sub)
            s = sum(r["Stop"] for r in sub)
            s4 = sum(r["S4"] for r in sub)
            s5 = sum(r["S5"] for r in sub)
            net = sum(r["FinalProfit"] for r in sub)
            gp = sum(max(0.0, r["FinalProfit"]) for r in sub)
            gl = sum(max(0.0, -r["FinalProfit"]) for r in sub)
            r10 = sum(r["R36_GE10000"] for r in sub if r["Stop"] == 1)
            ann_rows.append({
                "CandidateID": cid,
                "Year": y,
                "Completed": n,
                "Wins": w,
                "Stops": s,
                "StopPct": (100.0 * s / n) if n else None,
                "S4": s4,
                "S5": s5,
                "Net_USD": net,
                "PF": (gp / gl) if gl > 0 else None,
                "R36_GE10000": r10,
            })
    write_csv(OUT_DIR / "05_top5_annual_stability_2014_2026.csv", ann_rows)

    print("=== TOP 5 ANNUAL NET MATRIX (2014–2026) ===")
    hdr = f"{'CandidateID':46s} | " + " ".join(f"{y:>6d}" for y in range(2014, 2027)) + " | PosYr"
    print(hdr)
    for cid in annual_ids:
        yrs = [r for r in ann_rows if r["CandidateID"] == cid]
        pos = sum(1 for r in yrs if r["Net_USD"] > 0)
        vals = " ".join(f"{r['Net_USD']:+6.0f}" for r in yrs)
        print(f"{cid:46s} | {vals} | {pos:2d}/13")


if __name__ == "__main__":
    main()
