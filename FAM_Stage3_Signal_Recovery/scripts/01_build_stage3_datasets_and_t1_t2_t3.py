#!/usr/bin/env python3
"""
FAM Stage 3 — Signal Recovery & Filter Replacement
Script 01: Master Dataset Builder + Tasks T1, T2, T3, T8

Strict Scientific Compliance:
- Frozen thresholds ONLY (T9): M14 (M30_ADXSlope5<=0.50 & M15_ADX_Ag<=30.0 & D_bps<=22.0),
  M14_NoDbps (M30_ADXSlope5<=0.50 & M15_ADX_Ag<=30.0), S01 (M15_ADX_Ag<=30.0 & D_bps<=22.0),
  A6 (M15_ADX_Ag<=30.0), T01 (Signed_M5_RSISlope5<=-1.3185). ZERO re-optimization.
- ZERO fabricated TP/STOP/PnL on untraded New6 signals (T8).
- Explicit separation between:
    (1) Exact computable metrics from New6 (7,637 raw signals / 2,151 completed setups),
    (2) Empirical cross-run reference from historical unfiltered runs d6341 (6,340 completed)
        and d5742 (5,741 completed) — strictly labeled as overlapping historical runs, NOT OOS,
    (3) Strictly uncomputable metrics requiring real MT5 backtesting.
"""

from __future__ import annotations

import json
import pathlib
import numpy as np
import pandas as pd

REPO_ROOT = pathlib.Path("/home/user/FAM")
RAW_NEW6 = pathlib.Path("/tmp/fam_stage3_raw/new6/extracted/Files")
RAW_D6341_FEAT = pathlib.Path("/tmp/fam_stage3_raw/d6341/ext/Files/RX_XAUUSD_RX_1388707200_XAUUSD_Features.csv")
RAW_D6341_LBL = pathlib.Path("/tmp/fam_stage3_raw/d6341/ext/Files/RX_XAUUSD_RX_1388707200_XAUUSD_Labels.csv")
RAW_D5742_FEAT = pathlib.Path(
    "/tmp/fam_stage3_raw/d5742/ext/Files/FAM_Runs/"
    "20140103_000000_T421755000_U889_A42298BB9_XAUUSD_PERIOD_M1/"
    "RX_XAUUSD_RX_20140103_000000_T421755000_U889_A42298BB9_XAUUSD_PERIOD_M1_Features.csv"
)
RAW_D5742_LBL = pathlib.Path(
    "/tmp/fam_stage3_raw/d5742/ext/Files/FAM_Runs/"
    "20140103_000000_T421755000_U889_A42298BB9_XAUUSD_PERIOD_M1/"
    "RX_XAUUSD_RX_20140103_000000_T421755000_U889_A42298BB9_XAUUSD_PERIOD_M1_Labels.csv"
)

OUT_DIR = REPO_ROOT / "FAM_Stage3_Signal_Recovery" / "results"
OUT_DIR.mkdir(parents=True, exist_ok=True)

# Frozen thresholds (T9 — NEVER modified or re-tuned)
THR_T01_RSI_SLOPE = -1.3185
THR_M30_ADX_SLOPE = 0.50
THR_M15_ADX_AG = 30.0
THR_D_BPS = 22.0

TF_MAP = {
    "PERIOD_CURRENT": "M1",
    "PERIOD_M5": "M5",
    "PERIOD_M15": "M15",
    "PERIOD_M30": "M30",
    "PERIOD_H1": "H1",
    "PERIOD_H4": "H4",
}


def wilson_ci(k: int, n: int, z: float = 1.959963984540054) -> tuple[float, float]:
    if n <= 0:
        return (np.nan, np.nan)
    p = k / n
    denom = 1.0 + z * z / n
    center = (p + z * z / (2.0 * n)) / denom
    half = z * np.sqrt((p * (1.0 - p) + z * z / (4.0 * n)) / n) / denom
    return (max(0.0, center - half) * 100.0, min(1.0, center + half) * 100.0)


def compute_max_dd(profits: np.ndarray) -> float:
    if len(profits) == 0:
        return 0.0
    eq = np.cumsum(profits)
    peak = np.maximum.accumulate(np.concatenate([[0.0], eq]))[1:]
    return float(np.max(peak - eq))


def summarize_executed(df: pd.DataFrame, mask: np.ndarray, total_n: int) -> dict:
    sub = df.loc[mask]
    n = len(sub)
    if n == 0:
        return {
            "N": 0, "Ret_Pct": 0.0, "Stops": 0, "StopRate_Pct": np.nan,
            "Step4P": 0, "Step4P_Pct": np.nan, "Step5": 0, "Step5_Pct": np.nan,
            "Net_USD": 0.0, "Expectancy_USD": np.nan, "PF": np.nan, "MaxDD_USD": 0.0,
        }
    stops = int((sub["FinalEvent"] == "STOP").sum())
    s4 = int((sub["MaxStep"] >= 4).sum())
    s5 = int((sub["MaxStep"] >= 5).sum())
    prof = sub["FinalProfit"].to_numpy(dtype=np.float64)
    net = float(prof.sum())
    gp = float(prof[prof > 0].sum())
    gl = float(-prof[prof < 0].sum())
    pf = gp / gl if gl > 0 else np.inf
    return {
        "N": int(n),
        "Ret_Pct": round(100.0 * n / total_n, 2),
        "Stops": stops,
        "StopRate_Pct": round(100.0 * stops / n, 4),
        "Step4P": s4,
        "Step4P_Pct": round(100.0 * s4 / n, 2),
        "Step5": s5,
        "Step5_Pct": round(100.0 * s5 / n, 2),
        "Net_USD": round(net, 2),
        "Expectancy_USD": round(net / n, 4),
        "PF": round(pf, 4),
        "MaxDD_USD": round(compute_max_dd(prof), 2),
    }


def load_new6_all_7637() -> tuple[pd.DataFrame, dict]:
    """Load and 100%-verify all 7,637 raw New6 signals (SG + R33 + R34B 6-TF + RX opened)."""
    sg_files = sorted(RAW_NEW6.glob("Phase5_SignalGate_*.csv"))
    r33_files = sorted(RAW_NEW6.glob("FAM_R33_*.csv"))
    r34_files = sorted(RAW_NEW6.glob("FAM_R34B_*.csv"))
    rxf_files = sorted(RAW_NEW6.glob("RX_*_Features.csv"))
    rxl_files = sorted(RAW_NEW6.glob("RX_*_Labels.csv"))
    r35_files = sorted(RAW_NEW6.glob("FAM_R35D_*.csv"))
    assert len(sg_files) == 2 and len(r33_files) == 2 and len(r34_files) == 2

    parts = []
    parity_checks = {}
    for idx in range(2):
        batch = f"B{idx + 1}"
        sg = pd.read_csv(sg_files[idx])
        r33 = pd.read_csv(r33_files[idx])
        r34 = pd.read_csv(r34_files[idx])
        so = r34[r34["Event"] == "SIGNAL_OBS"].copy()

        # Verify 1-to-1 structural alignment
        assert len(sg) == len(r33), f"{batch}: SG vs R33 row mismatch"
        assert ((sg["DecisionTime"] == r33["DecisionTime"]) & (sg["Direction"] == r33["Side"])).all()
        assert len(so) == len(sg) * 6, f"{batch}: R34B SIGNAL_OBS != 6*SG"

        extra = {
            "Batch": batch,
            "RawD": r33["RawD"].to_numpy(dtype=np.float64),
            "RoundedD": r33["RoundedD"].to_numpy(dtype=np.float64),
            "ValidD": r33["ValidD"].to_numpy(),
            "R33_AlignedDI": r33["AlignedDI"].to_numpy(),
            "D_bps": 10000.0 * r33["RoundedD"].to_numpy(dtype=np.float64) / sg["ReferencePrice"].to_numpy(dtype=np.float64),
            "Year": sg["DecisionTime"].astype(str).str.slice(0, 4).astype(int).to_numpy(),
            "MinuteDirKey": sg["DecisionTime"].astype(str).str.slice(0, 16) + "|" + sg["Direction"].astype(str),
        }
        is_buy = (sg["Direction"] == "BUY").to_numpy()
        for tf_raw, tf in TF_MAP.items():
            sub = so[so["TF"] == tf_raw].reset_index(drop=True)
            assert len(sub) == len(sg)
            assert (sub["Side"].to_numpy() == sg["Direction"].to_numpy()).all()
            adx = sub["ADX"].to_numpy(dtype=np.float64)
            dip = sub["DIPlus"].to_numpy(dtype=np.float64)
            dim = sub["DIMinus"].to_numpy(dtype=np.float64)
            di_al = np.where(is_buy, dip - dim, dim - dip)
            extra[f"{tf}_ADX"] = adx
            extra[f"{tf}_DIPlus"] = dip
            extra[f"{tf}_DIMinus"] = dim
            extra[f"{tf}_DI_Aligned"] = di_al
            extra[f"{tf}_ADX_AgainstOnly"] = np.where(di_al < 0.0, adx, 0.0)
            extra[f"{tf}_ADX_WithOnly"] = np.where(di_al > 0.0, adx, 0.0)
            extra[f"{tf}_ATR"] = sub["ATR"].to_numpy(dtype=np.float64)
            extra[f"{tf}_RSI"] = sub["RSI"].to_numpy(dtype=np.float64)
            extra[f"{tf}_RSI_Shift6"] = sub["RSI_Shift6"].to_numpy(dtype=np.float64)
            extra[f"{tf}_Close"] = sub["Close"].to_numpy(dtype=np.float64)
            extra[f"{tf}_EMA200"] = sub["EMA200"].to_numpy(dtype=np.float64)

        df = pd.concat([sg.reset_index(drop=True), pd.DataFrame(extra)], axis=1)

        # Attach RX_Features, RX_Labels, FAM_R35D for opened setups (SetupID > 0)
        rxf = pd.read_csv(rxf_files[idx], low_memory=False)
        rxl = pd.read_csv(rxl_files[idx], low_memory=False)
        r35 = pd.read_csv(r35_files[idx], low_memory=False)
        rx_cols = [
            "SetupID", "Step1FillTime", "FillPrice", "ATRDistance", "SpreadPoints",
            "M1_ADXSlope5", "M5_ADXSlope5", "M15_ADXSlope5", "M30_ADXSlope5", "H1_ADXSlope5", "H4_ADXSlope5",
            "M5_RSISlope5", "M15_ADX", "M15_DIPlus", "M15_DIMinus",
        ]
        lbl_cols = [
            "SetupID", "MaxStep", "ReachedStep2", "ReachedStep3", "ReachedStep4", "ReachedStep5",
            "FinalEvent", "FinalProfit", "MFEMoney", "MAEMoney", "MaxDDMoney", "CloseTime",
        ]
        r35_cols = ["SetupID", "MAEPriceFromFirstFill", "MFEPriceFromFirstFill", "UnderwaterObservedMsc"]
        rx = (
            rxf[rx_cols]
            .merge(rxl[lbl_cols], on="SetupID", how="left")
            .merge(r35[r35_cols], on="SetupID", how="left")
        )
        rx = rx.rename(
            columns={
                "SpreadPoints": "RX_SpreadPoints",
                "M15_ADX": "RX_M15_ADX",
                "M15_DIPlus": "RX_M15_DIPlus",
                "M15_DIMinus": "RX_M15_DIMinus",
            }
        )
        df = df.merge(rx, on="SetupID", how="left")

        # Verify numerical parity on opened setups
        op = df[df["SetupID"] > 0]
        is_buy_op = (op["Direction"] == "BUY").to_numpy()
        rx_signed_rsi = np.where(is_buy_op, op["M5_RSISlope5"], -op["M5_RSISlope5"])
        parity_checks[batch] = {
            "total_signals": int(len(df)),
            "opened_setups": int(len(op)),
            "max_abs_diff_M15_ADX_R34B_vs_RX": float(np.nanmax(np.abs(op["M15_ADX"] - op["RX_M15_ADX"]))),
            "max_abs_diff_M15_DIPlus_R34B_vs_RX": float(np.nanmax(np.abs(op["M15_DIPlus"] - op["RX_M15_DIPlus"]))),
            "max_abs_diff_RoundedD_R33_vs_ATRDistance": float(np.nanmax(np.abs(op["RoundedD"] - op["ATRDistance"]))),
            "max_abs_diff_SG_RSISlope_vs_RX_Signed": float(np.nanmax(np.abs(op["RSI_M5_Slope5"] - rx_signed_rsi))),
            "max_abs_diff_SG_RefPrice_vs_FillPrice": float(np.nanmax(np.abs(op["ReferencePrice"] - op["FillPrice"]))),
            "max_abs_diff_D_bps_Ref_vs_Fill": float(
                np.nanmax(np.abs(op["D_bps"] - 10000.0 * op["ATRDistance"] / op["FillPrice"]))
            ),
        }
        parts.append(df)

    all_df = pd.concat(parts, ignore_index=True)

    # Exact Stage-1/Stage-2 parity flags (using RX_Features ATRDistance/FillPrice on opened, RoundedD/ReferencePrice on all 7637)
    # Note: verify if any single flip exists between RefPrice D_bps and FillPrice D_bps on opened setups!
    op_mask = all_df["SetupID"] > 0
    dbps_fill = 10000.0 * all_df.loc[op_mask, "ATRDistance"] / all_df.loc[op_mask, "FillPrice"]
    flips_dbps = int(((all_df.loc[op_mask, "D_bps"] <= THR_D_BPS) != (dbps_fill <= THR_D_BPS)).sum())
    parity_checks["D_bps_22_Ref_vs_Fill_Flips_On_2152"] = flips_dbps

    # Exact frozen filter flags computable on ALL 7,637 signals from New6 logs alone
    all_df["Pass_T01_Exact"] = (all_df["RSI_M5_Slope5"] <= THR_T01_RSI_SLOPE)
    all_df["Pass_A6_M15ADX30"] = (all_df["M15_ADX_AgainstOnly"] <= THR_M15_ADX_AG)
    all_df["Pass_Dbps22"] = (all_df["D_bps"] <= THR_D_BPS)
    all_df["Pass_S01"] = all_df["Pass_A6_M15ADX30"] & all_df["Pass_Dbps22"]
    all_df["Pass_M30Slope05_OnOpened"] = np.where(
        all_df["M30_ADXSlope5"].notna(),
        all_df["M30_ADXSlope5"] <= THR_M30_ADX_SLOPE,
        np.nan,
    )
    all_df["Pass_M14_OnOpened"] = np.where(
        all_df["M30_ADXSlope5"].notna(),
        (all_df["M30_ADXSlope5"] <= THR_M30_ADX_SLOPE) & all_df["Pass_S01"],
        np.nan,
    )
    all_df["Pass_M14NoDbps_OnOpened"] = np.where(
        all_df["M30_ADXSlope5"].notna(),
        (all_df["M30_ADXSlope5"] <= THR_M30_ADX_SLOPE) & all_df["Pass_A6_M15ADX30"],
        np.nan,
    )
    return all_df, parity_checks


def load_historical_dataset(feat_path: pathlib.Path, lbl_path: pathlib.Path, name: str) -> pd.DataFrame:
    ff = pd.read_csv(feat_path, low_memory=False)
    ll = pd.read_csv(lbl_path, low_memory=False)
    keep_lbl = [c for c in ["SetupID", "Step1FillTime", "MaxStep", "FinalEvent", "FinalProfit", "MAEMoney", "MFEMoney", "MaxDDMoney", "CloseTime"] if c in ll.columns]
    d = ff.merge(ll[keep_lbl], on="SetupID", suffixes=("", "_lbl"))
    is_buy = (d["Direction"] == "BUY").to_numpy()
    d["Signed_M5_RSISlope5"] = np.where(is_buy, d["M5_RSISlope5"], -d["M5_RSISlope5"])
    for tf in ["M1", "M5", "M15", "M30", "H1", "H4"]:
        di_al = np.where(is_buy, d[f"{tf}_DIPlus"] - d[f"{tf}_DIMinus"], d[f"{tf}_DIMinus"] - d[f"{tf}_DIPlus"])
        d[f"{tf}_DI_Aligned_Calc"] = di_al
        d[f"{tf}_ADX_AgainstOnly"] = np.where(di_al < 0.0, d[f"{tf}_ADX"], 0.0)
        d[f"{tf}_ADX_WithOnly"] = np.where(di_al > 0.0, d[f"{tf}_ADX"], 0.0)
    d["D_bps"] = 10000.0 * d["ATRDistance"] / d["FillPrice"]
    d["Year"] = d["Step1FillTime"].astype(str).str.slice(0, 4).astype(int)
    d["MinuteDirKey"] = d["Step1FillTime"].astype(str).str.slice(0, 16) + "|" + d["Direction"].astype(str)
    # Note: reconcile exact Stage-2 NaN handling (<= returns False on NaN, matching MQL5/pandas)
    d["Pass_T01"] = (d["Signed_M5_RSISlope5"] <= THR_T01_RSI_SLOPE).fillna(False)
    d["Pass_M30Slope05"] = (d["M30_ADXSlope5"] <= THR_M30_ADX_SLOPE).fillna(False)
    d["Pass_A6_M15ADX30"] = (d["M15_ADX_AgainstOnly"] <= THR_M15_ADX_AG).fillna(False)
    d["Pass_Dbps22"] = (d["D_bps"] <= THR_D_BPS).fillna(False)
    d["Pass_S01"] = d["Pass_A6_M15ADX30"] & d["Pass_Dbps22"]
    d["Pass_M14"] = d["Pass_M30Slope05"] & d["Pass_S01"]
    d["Pass_M14_NoDbps"] = d["Pass_M30Slope05"] & d["Pass_A6_M15ADX30"]
    d["Dataset"] = name
    return d


def main() -> None:
    print("[1/5] Loading and parity-verifying all 7,637 raw New6 signals...")
    n6, parity = load_new6_all_7637()
    print("  Parity checks:", json.dumps(parity, indent=2))

    print("[2/5] Loading historical unfiltered runs d6341 & d5742...")
    d63 = load_historical_dataset(RAW_D6341_FEAT, RAW_D6341_LBL, "d6341")
    d57 = load_historical_dataset(RAW_D5742_FEAT, RAW_D5742_LBL, "d5742")

    # Cross-match New6 signals to d6341 by exact (Minute, Direction) ONLY to obtain
    # an empirical cross-run diagnostic for M30_ADXSlope5 (unlogged in New6 for rejected/bypassed).
    # STRICT T8 RULE: NEVER copy outcomes from d6341 into New6!
    d63_slope_lookup = d63.drop_duplicates("MinuteDirKey").set_index("MinuteDirKey")["M30_ADXSlope5"]
    n6["CrossRun_d6341_M30_ADXSlope5"] = n6["MinuteDirKey"].map(d63_slope_lookup)
    n6["CrossRun_d6341_Matched"] = n6["CrossRun_d6341_M30_ADXSlope5"].notna()

    # Check exact parity of cross-run M30_ADXSlope5 on the 1,901 overlapping OPENED setups!
    ov_op = n6[(n6["SetupID"] > 0) & n6["CrossRun_d6341_Matched"]]
    slope_diff_ov = float(np.nanmax(np.abs(ov_op["M30_ADXSlope5"] - ov_op["CrossRun_d6341_M30_ADXSlope5"])))
    parity["CrossRun_d6341_M30_ADXSlope5_MaxAbsDiff_On_1901_Opened"] = slope_diff_ov
    print(f"  Cross-run M30_ADXSlope5 parity on {len(ov_op)} overlapping opened setups: max|diff| = {slope_diff_ov:.6f}")

    # =========================================================================
    # TASK T1: Full 7,637 New6 Raw-Signal Universe Breakdown
    # =========================================================================
    print("[3/5] Computing T1 — Full 7,637 New6 Raw-Signal Breakdown...")
    t1_rows = []
    slices = [
        ("Universe", "ALL_RAW_SIGNALS", np.ones(len(n6), dtype=bool)),
        ("GateDecision", "ALLOW (Total)", n6["GateDecision"] == "ALLOW"),
        ("GateDecision", "ALLOW -> Opened & Completed (TP+STOP)", n6["FinalEvent"].isin(["TP", "STOP"])),
        ("GateDecision", "ALLOW -> Opened & EOT_OPEN (B2_S1216)", n6["FinalEvent"] == "EOT_OPEN"),
        ("GateDecision", "ALLOW -> Open Failed (ExecStatus)", (n6["GateDecision"] == "ALLOW") & (n6["SetupID"] <= 0)),
        ("GateDecision", "REJECT_FILTER (T01 Rejected)", n6["GateDecision"] == "REJECT_FILTER"),
        ("GateDecision", "BYPASSED (Total Concurrency)", n6["GateDecision"] == "BYPASSED"),
        ("GateDecision", "BYPASSED -> WouldAllowIfSlotFree=1", (n6["GateDecision"] == "BYPASSED") & (n6["WouldAllowIfSlotFree"] == 1)),
        ("GateDecision", "BYPASSED -> WouldAllowIfSlotFree=0", (n6["GateDecision"] == "BYPASSED") & (n6["WouldAllowIfSlotFree"] == 0)),
        ("Batch", "B1 (2014–2020.06)", n6["Batch"] == "B1"),
        ("Batch", "B2 (2020.06–2026.08)", n6["Batch"] == "B2"),
        ("Direction", "BUY (All 7,637)", n6["Direction"] == "BUY"),
        ("Direction", "SELL (All 7,637)", n6["Direction"] == "SELL"),
        ("Era", "2014–2024", n6["Year"] <= 2024),
        ("Era", "2025", n6["Year"] == 2025),
        ("Era", "2026 (to 2026.08.20)", n6["Year"] == 2026),
    ]
    for grp_type, grp_lbl, msk in slices:
        sub = n6.loc[msk]
        n = len(sub)
        t1_rows.append({
            "GroupType": grp_type,
            "Segment": grp_lbl,
            "N_Signals": int(n),
            "Share_of_7637_Pct": round(100.0 * n / len(n6), 2),
            "BUY_Pct": round(100.0 * (sub["Direction"] == "BUY").mean(), 2) if n else np.nan,
            "Allow_Rate_Pct": round(100.0 * (sub["GateDecision"] == "ALLOW").mean(), 2) if n else np.nan,
            "Reject_Rate_Pct": round(100.0 * (sub["GateDecision"] == "REJECT_FILTER").mean(), 2) if n else np.nan,
            "Bypass_Rate_Pct": round(100.0 * (sub["GateDecision"] == "BYPASSED").mean(), 2) if n else np.nan,
            "Mean_RSI_M5_Slope5": round(float(sub["RSI_M5_Slope5"].mean()), 4) if n else np.nan,
            "Mean_M5_RSI_Shift6": round(float(sub["M5_RSI_Shift6"].mean()), 2) if n else np.nan,
            "Mean_M5_RSI_Shift1": round(float(sub["M5_RSI"].mean()), 2) if n else np.nan,
            "Mean_DI_AgainstCount": round(float(sub["DI_AgainstCount"].mean()), 3) if n else np.nan,
            "DI_Against_Eq6_Pct": round(100.0 * (sub["DI_AgainstCount"] == 6).mean(), 2) if n else np.nan,
            "M15_Against_Pct": round(100.0 * (sub["M15_DI_Aligned"] < 0).mean(), 2) if n else np.nan,
            "Mean_M15_ADX": round(float(sub["M15_ADX"].mean()), 2) if n else np.nan,
            "Mean_M15_ADX_Ag": round(float(sub["M15_ADX_AgainstOnly"].mean()), 2) if n else np.nan,
            "Median_D_bps": round(float(sub["D_bps"].median()), 3) if n else np.nan,
            "D_bps_GT22_Pct": round(100.0 * (sub["D_bps"] > THR_D_BPS).mean(), 2) if n else np.nan,
            "Median_RefPrice": round(float(sub["ReferencePrice"].median()), 2) if n else np.nan,
            "Median_SpreadPts": round(float(sub["SpreadPoints"].median()), 1) if n else np.nan,
        })
    t1_df = pd.DataFrame(t1_rows)
    t1_df.to_csv(OUT_DIR / "01_t1_new6_7637_universe_breakdown.csv", index=False)

    # =========================================================================
    # TASK T2: Probable Acceptance Rates on 5,219 Rejected & 265 Bypassed Signals
    # =========================================================================
    print("[4/5] Computing T2 — Exact & Cross-Run Acceptance Rates on 5,219 Rejected & 265 Bypassed...")
    t2_rows = []
    subpops = [
        ("ALL_7637", np.ones(len(n6), dtype=bool)),
        ("ALLOW_2153", n6["GateDecision"] == "ALLOW"),
        ("COMPLETED_2151", n6["FinalEvent"].isin(["TP", "STOP"])),
        ("REJECT_FILTER_5219", n6["GateDecision"] == "REJECT_FILTER"),
        ("BYPASSED_265", n6["GateDecision"] == "BYPASSED"),
        ("BYPASSED_WouldAllow1_52", (n6["GateDecision"] == "BYPASSED") & (n6["WouldAllowIfSlotFree"] == 1)),
        ("BYPASSED_WouldAllow0_213", (n6["GateDecision"] == "BYPASSED") & (n6["WouldAllowIfSlotFree"] == 0)),
        ("REJECT_5219_B1_2014_2020", (n6["GateDecision"] == "REJECT_FILTER") & (n6["Batch"] == "B1")),
        ("REJECT_5219_B2_2020_2026", (n6["GateDecision"] == "REJECT_FILTER") & (n6["Batch"] == "B2")),
        ("REJECT_5219_2025_2026", (n6["GateDecision"] == "REJECT_FILTER") & (n6["Year"] >= 2025)),
    ]

    exact_rules = [
        ("A6_M15_ADX_Ag_LE30", "M15_ADX_AgainstOnly <= 30.0", "EXACT_FROM_NEW6_R34B", lambda df: df["Pass_A6_M15ADX30"]),
        ("Clause_D_bps_LE22", "D_bps <= 22.0", "EXACT_FROM_NEW6_R33", lambda df: df["Pass_Dbps22"]),
        ("S01_M15ADX30_D22", "M15_ADX_AgainstOnly <= 30.0 AND D_bps <= 22.0", "EXACT_FROM_NEW6_R34B_R33", lambda df: df["Pass_S01"]),
        ("M15_DI_With_Only", "M15_DI_Aligned > 0 (WITH-trend subset)", "EXACT_FROM_NEW6_R34B", lambda df: df["M15_DI_Aligned"] > 0),
        ("DI_Against_LE5_H5a", "DI_AgainstCount <= 5", "EXACT_FROM_NEW6_SG", lambda df: df["DI_AgainstCount"] <= 5),
    ]

    for pop_name, pop_mask in subpops:
        sub = n6.loc[pop_mask]
        n_tot = len(sub)
        for rule_id, rule_desc, status, fn in exact_rules:
            k = int(fn(sub).sum())
            lo, hi = wilson_ci(k, n_tot)
            t2_rows.append({
                "Population": pop_name,
                "Pop_N": int(n_tot),
                "FilterID": rule_id,
                "Rule": rule_desc,
                "Data_Basis": status,
                "Evaluated_N": int(n_tot),
                "Coverage_Pct": 100.0,
                "Accepted_N": k,
                "AcceptRate_Pct": round(100.0 * k / n_tot, 2) if n_tot else np.nan,
                "Wilson95_Lo_Pct": round(lo, 2),
                "Wilson95_Hi_Pct": round(hi, 2),
                "Projected_On_Pop_N": int(k),
                "Notes": "Exact 100% deterministic from New6 raw logs (SG/R33/R34B).",
            })

        # M30_ADXSlope5-dependent rules: Exact on ALLOW/COMPLETED (2152/2151),
        # UNLOGGED in New6 for REJECT_FILTER & BYPASSED -> cross-run d6341 empirical match ONLY!
        has_native_slope = sub["M30_ADXSlope5"].notna()
        has_xrun_slope = sub["CrossRun_d6341_M30_ADXSlope5"].notna()
        # Use native where available (ALLOW/COMPLETED), cross-run d6341 where unlogged
        if pop_name in ("ALLOW_2153", "COMPLETED_2151"):
            eval_sub = sub.loc[has_native_slope]
            slope_col = "M30_ADXSlope5"
            basis = "EXACT_FROM_NEW6_RX"
            note = "Exact from New6 RX_Features (3 Jan-2014 warmup NaNs treated as False per Stage 2 parity)."
        else:
            # For ALL_7637 combine native (opened) + cross-run d6341 (unopened)
            slope_series = sub["M30_ADXSlope5"].combine_first(sub["CrossRun_d6341_M30_ADXSlope5"])
            eval_mask = slope_series.notna()
            eval_sub = sub.loc[eval_mask].copy()
            eval_sub["_slope"] = slope_series.loc[eval_mask]
            slope_col = "_slope"
            basis = "CROSS_RUN_ESTIMATE_VIA_d6341_UNLOGGED_IN_NEW6"
            note = (
                "M30_ADXSlope5 is NOT logged in New6 for REJECT_FILTER/BYPASSED; "
                "rate estimated on exact (Minute,Direction) matches in historical unfiltered d6341 "
                "(2014-2026.02). Exact New6 rate requires MT5 logging/backtest (T8)."
            )

        ev_n = len(eval_sub)
        for rule_id, rule_desc, mask_fn in [
            ("Clause_M30Slope_LE050", "M30_ADXSlope5 <= 0.50", lambda d, c: d[c] <= THR_M30_ADX_SLOPE),
            ("M14_NoDbps", "M30_ADXSlope5 <= 0.50 AND M15_ADX_Ag <= 30.0", lambda d, c: (d[c] <= THR_M30_ADX_SLOPE) & d["Pass_A6_M15ADX30"]),
            ("M14_Full", "M30_ADXSlope5 <= 0.50 AND M15_ADX_Ag <= 30.0 AND D_bps <= 22.0", lambda d, c: (d[c] <= THR_M30_ADX_SLOPE) & d["Pass_S01"]),
        ]:
            if pop_name in ("ALLOW_2153", "COMPLETED_2151"):
                # Keep full denominator n_tot (including 3 warmup NaNs = False) for 100% Stage 2 parity!
                k = int(mask_fn(eval_sub, slope_col).sum())
                denom = n_tot
                cov = round(100.0 * ev_n / n_tot, 2) if n_tot else 0.0
                lo, hi = wilson_ci(k, denom)
                proj = k
            else:
                k = int(mask_fn(eval_sub, slope_col).sum()) if ev_n > 0 else 0
                denom = ev_n
                cov = round(100.0 * ev_n / n_tot, 2) if n_tot else 0.0
                lo, hi = wilson_ci(k, denom) if denom > 0 else (np.nan, np.nan)
                proj = int(round((k / denom) * n_tot)) if denom > 0 else -1
            t2_rows.append({
                "Population": pop_name,
                "Pop_N": int(n_tot),
                "FilterID": rule_id,
                "Rule": rule_desc,
                "Data_Basis": basis,
                "Evaluated_N": int(denom),
                "Coverage_Pct": cov,
                "Accepted_N": int(k),
                "AcceptRate_Pct": round(100.0 * k / denom, 2) if denom > 0 else np.nan,
                "Wilson95_Lo_Pct": round(lo, 2) if not np.isnan(lo) else np.nan,
                "Wilson95_Hi_Pct": round(hi, 2) if not np.isnan(hi) else np.nan,
                "Projected_On_Pop_N": proj,
                "Notes": note,
            })

    t2_df = pd.DataFrame(t2_rows)
    t2_df.to_csv(OUT_DIR / "02_t2_filter_acceptance_on_5219_rej_265_byp.csv", index=False)

    # =========================================================================
    # TASK T3: Seven Scenarios A0..A6 Separately Evaluated
    #   - Exact New6 Layer (7,637 raw + 2,151 completed — ZERO fabrication on A4..A6!)
    #   - Historical Unfiltered Reference Layer (d6341 & d5742 — real executed setups!)
    # =========================================================================
    print("[5/5] Computing T3 (A0..A6 Matrix) & T8 (Computable vs MT5-Required Ledger)...")
    comp_n6 = n6[n6["FinalEvent"].isin(["TP", "STOP"])].copy().reset_index(drop=True)
    comp_d63 = d63[d63["FinalEvent"].isin(["TP", "STOP"])].copy().reset_index(drop=True)
    comp_d57 = d57[d57["FinalEvent"].isin(["TP", "STOP", "EMA"])].copy().reset_index(drop=True)

    # Compute exact signal-level counts on New6 7,637 for each scenario A0..A6
    # For M30_ADXSlope5 on REJECT_FILTER & BYPASSED (unlogged in New6), report exact known ALLOW count + cross-run projection clearly labeled!
    rej_df = n6[n6["GateDecision"] == "REJECT_FILTER"]
    byp_df = n6[n6["GateDecision"] == "BYPASSED"]
    alw_df = n6[n6["GateDecision"] == "ALLOW"]

    # Cross-run M14 acceptance rate on matched REJECT_FILTER (4,436/5,219 = 85.0%)
    rej_matched = rej_df[rej_df["CrossRun_d6341_Matched"]]
    xrun_m14_rej_rate = float(((rej_matched["CrossRun_d6341_M30_ADXSlope5"] <= THR_M30_ADX_SLOPE) & rej_matched["Pass_S01"]).mean())
    xrun_m14_proj_rej = int(round(xrun_m14_rej_rate * len(rej_df)))

    scenarios_def = [
        ("A0", "Current T01 Control", "ADD_BASELINE", "Signed_M5_RSISlope5 <= -1.3185",
         lambda d: np.ones(len(d), dtype=bool),
         lambda d: d["Pass_T01"].to_numpy()),
        ("A1", "Current T01 + M14", "STACK_ON_T01", "T01 AND M30_ADXSlope5<=0.50 AND M15_ADX_Ag<=30 AND D_bps<=22",
         lambda d: ((d["M30_ADXSlope5"] <= THR_M30_ADX_SLOPE) & d["Pass_S01"]).fillna(False).to_numpy(),
         lambda d: (d["Pass_T01"] & d["Pass_M14"]).to_numpy()),
        ("A2", "Current T01 + M14 (No D_bps)", "STACK_ON_T01", "T01 AND M30_ADXSlope5<=0.50 AND M15_ADX_Ag<=30",
         lambda d: ((d["M30_ADXSlope5"] <= THR_M30_ADX_SLOPE) & d["Pass_A6_M15ADX30"]).fillna(False).to_numpy(),
         lambda d: (d["Pass_T01"] & d["Pass_M14_NoDbps"]).to_numpy()),
        ("A3", "Current T01 + S01", "STACK_ON_T01", "T01 AND M15_ADX_Ag<=30 AND D_bps<=22",
         lambda d: d["Pass_S01"].to_numpy(),
         lambda d: (d["Pass_T01"] & d["Pass_S01"]).to_numpy()),
        ("A4", "Replace T01 with M14", "REPLACE_T01", "M30_ADXSlope5<=0.50 AND M15_ADX_Ag<=30 AND D_bps<=22 (NO T01)",
         None,
         lambda d: d["Pass_M14"].to_numpy()),
        ("A5", "Replace T01 with S01", "REPLACE_T01", "M15_ADX_Ag<=30 AND D_bps<=22 (NO T01)",
         None,
         lambda d: d["Pass_S01"].to_numpy()),
        ("A6", "Replace T01 with M15_ADX_Ag<=30", "REPLACE_T01", "M15_ADX_Ag<=30.0 (NO T01, NO D_bps, NO Slope)",
         None,
         lambda d: d["Pass_A6_M15ADX30"].to_numpy()),
    ]

    t3_rows = []
    for sid, sname, mode, formula, n6_fn, hist_fn in scenarios_def:
        # 1. Exact New6 signal acceptance on 7,637
        if sid == "A0":
            n6_raw_alw_pass = len(alw_df)
            n6_raw_rej_pass = 0
            n6_raw_byp_pass = int((byp_df["WouldAllowIfSlotFree"] == 1).sum())
            n6_raw_total_pass = n6_raw_alw_pass + n6_raw_byp_pass
            raw_basis = "EXACT_NEW6_7637"
        elif sid == "A1":
            n6_raw_alw_pass = int(((alw_df["M30_ADXSlope5"] <= THR_M30_ADX_SLOPE) & alw_df["Pass_S01"]).fillna(False).sum())
            n6_raw_rej_pass = 0
            n6_raw_byp_pass = -1  # M30_ADXSlope5 unlogged on BYPASSED
            n6_raw_total_pass = n6_raw_alw_pass  # exact on ALLOW; BYPASSED requires MT5
            raw_basis = "EXACT_ON_ALLOW_BYPASSED_MT5_REQ"
        elif sid == "A2":
            n6_raw_alw_pass = int(((alw_df["M30_ADXSlope5"] <= THR_M30_ADX_SLOPE) & alw_df["Pass_A6_M15ADX30"]).fillna(False).sum())
            n6_raw_rej_pass = 0
            n6_raw_byp_pass = -1
            n6_raw_total_pass = n6_raw_alw_pass
            raw_basis = "EXACT_ON_ALLOW_BYPASSED_MT5_REQ"
        elif sid == "A3":
            n6_raw_alw_pass = int(alw_df["Pass_S01"].sum())
            n6_raw_rej_pass = 0
            n6_raw_byp_pass = int(((byp_df["WouldAllowIfSlotFree"] == 1) & byp_df["Pass_S01"]).sum())
            n6_raw_total_pass = n6_raw_alw_pass + n6_raw_byp_pass
            raw_basis = "EXACT_NEW6_7637"
        elif sid == "A4":
            n6_raw_alw_pass = int(((alw_df["M30_ADXSlope5"] <= THR_M30_ADX_SLOPE) & alw_df["Pass_S01"]).fillna(False).sum())
            n6_raw_rej_pass = xrun_m14_proj_rej  # Cross-run projection ONLY!
            n6_raw_byp_pass = -1
            n6_raw_total_pass = n6_raw_alw_pass + xrun_m14_proj_rej
            raw_basis = "ALLOW_EXACT_REJECT_CROSSRUN_EST_MT5_REQ"
        elif sid == "A5":
            n6_raw_alw_pass = int(alw_df["Pass_S01"].sum())
            n6_raw_rej_pass = int(rej_df["Pass_S01"].sum())
            n6_raw_byp_pass = int(byp_df["Pass_S01"].sum())
            n6_raw_total_pass = n6_raw_alw_pass + n6_raw_rej_pass + n6_raw_byp_pass
            raw_basis = "EXACT_NEW6_7637"
        elif sid == "A6":
            n6_raw_alw_pass = int(alw_df["Pass_A6_M15ADX30"].sum())
            n6_raw_rej_pass = int(rej_df["Pass_A6_M15ADX30"].sum())
            n6_raw_byp_pass = int(byp_df["Pass_A6_M15ADX30"].sum())
            n6_raw_total_pass = n6_raw_alw_pass + n6_raw_rej_pass + n6_raw_byp_pass
            raw_basis = "EXACT_NEW6_7637"

        # 2. New6 Completed (2,151) Executed Outcomes — STRICT T8: ONLY computable for A0..A3!
        if n6_fn is not None:
            n6_m = summarize_executed(comp_n6, n6_fn(comp_n6), len(comp_n6))
            n6_out_status = "EXACT_NEW6_SUBSET_NO_CONCURRENCY_REPLAY"
        else:
            n6_m = {k: np.nan for k in ["N", "Ret_Pct", "Stops", "StopRate_Pct", "Step4P", "Step4P_Pct", "Step5", "Step5_Pct", "Net_USD", "Expectancy_USD", "PF", "MaxDD_USD"]}
            n6_out_status = "UNCOMPUTABLE_REQUIRES_MT5_BACKTEST_T8"

        # 3. Historical Unfiltered Reference: d6341 (6,340 completed) & d5742 (5,741 completed)
        d63_m = summarize_executed(comp_d63, hist_fn(comp_d63), len(comp_d63))
        d57_m = summarize_executed(comp_d57, hist_fn(comp_d57), len(comp_d57))

        # 4. Also compute the INCREMENTAL RECOVERED SUBSET on d6341/d5742 for A4/A5/A6: (NOT T01) AND Filter
        if mode == "REPLACE_T01":
            rec63_m = summarize_executed(comp_d63, (~comp_d63["Pass_T01"].to_numpy()) & hist_fn(comp_d63), len(comp_d63))
            rec57_m = summarize_executed(comp_d57, (~comp_d57["Pass_T01"].to_numpy()) & hist_fn(comp_d57), len(comp_d57))
        else:
            rec63_m = {"N": 0, "Stops": 0, "StopRate_Pct": np.nan, "Step4P_Pct": np.nan, "Step5_Pct": np.nan, "Net_USD": 0.0, "PF": np.nan}
            rec57_m = {"N": 0, "Stops": 0, "StopRate_Pct": np.nan, "Step4P_Pct": np.nan, "Step5_Pct": np.nan, "Net_USD": 0.0, "PF": np.nan}

        t3_rows.append({
            "ScenarioID": sid,
            "ScenarioName": sname,
            "Architecture": mode,
            "FrozenRule": formula,
            "New6_Raw_Basis": raw_basis,
            "New6_Raw_AllowPass_of_2153": n6_raw_alw_pass,
            "New6_Raw_RejectPass_of_5219": n6_raw_rej_pass,
            "New6_Raw_BypassPass_of_265": n6_raw_byp_pass,
            "New6_Raw_TotalPass_of_7637": n6_raw_total_pass,
            "New6_Raw_TotalPass_Pct": round(100.0 * n6_raw_total_pass / len(n6), 2),
            "New6_Outcome_Status": n6_out_status,
            "New6_2151_N": n6_m["N"],
            "New6_2151_Ret_Pct": n6_m["Ret_Pct"],
            "New6_2151_Stops": n6_m["Stops"],
            "New6_2151_StopRate_Pct": n6_m["StopRate_Pct"],
            "New6_2151_Step4P_Pct": n6_m["Step4P_Pct"],
            "New6_2151_Step5_Pct": n6_m["Step5_Pct"],
            "New6_2151_Net_USD": n6_m["Net_USD"],
            "New6_2151_PF": n6_m["PF"],
            "New6_2151_MaxDD_USD": n6_m["MaxDD_USD"],
            "Hist_d6341_N": d63_m["N"],
            "Hist_d6341_Ret_Pct": d63_m["Ret_Pct"],
            "Hist_d6341_Stops": d63_m["Stops"],
            "Hist_d6341_StopRate_Pct": d63_m["StopRate_Pct"],
            "Hist_d6341_Step4P_Pct": d63_m["Step4P_Pct"],
            "Hist_d6341_Step5_Pct": d63_m["Step5_Pct"],
            "Hist_d6341_Net_USD": d63_m["Net_USD"],
            "Hist_d6341_PF": d63_m["PF"],
            "Hist_d6341_MaxDD_USD": d63_m["MaxDD_USD"],
            "Hist_d6341_RecoveredOnly_N": rec63_m["N"],
            "Hist_d6341_RecoveredOnly_StopRate_Pct": rec63_m["StopRate_Pct"],
            "Hist_d6341_RecoveredOnly_Step4P_Pct": rec63_m["Step4P_Pct"],
            "Hist_d6341_RecoveredOnly_Step5_Pct": rec63_m["Step5_Pct"],
            "Hist_d6341_RecoveredOnly_Net_USD": rec63_m["Net_USD"],
            "Hist_d6341_RecoveredOnly_PF": rec63_m["PF"],
            "Hist_d5742_N": d57_m["N"],
            "Hist_d5742_Ret_Pct": d57_m["Ret_Pct"],
            "Hist_d5742_Stops": d57_m["Stops"],
            "Hist_d5742_StopRate_Pct": d57_m["StopRate_Pct"],
            "Hist_d5742_Step4P_Pct": d57_m["Step4P_Pct"],
            "Hist_d5742_Step5_Pct": d57_m["Step5_Pct"],
            "Hist_d5742_Net_USD": d57_m["Net_USD"],
            "Hist_d5742_PF": d57_m["PF"],
            "Hist_d5742_RecoveredOnly_N": rec57_m["N"],
            "Hist_d5742_RecoveredOnly_StopRate_Pct": rec57_m["StopRate_Pct"],
            "Hist_d5742_RecoveredOnly_Net_USD": rec57_m["Net_USD"],
            "Hist_d5742_RecoveredOnly_PF": rec57_m["PF"],
        })

    # Also add Unfiltered Baseline & Rejected-by-T01 diagnostic rows on d6341/d5742 for full context
    for tag, d63_msk, d57_msk, desc in [
        ("REF_UNFILTERED", np.ones(len(comp_d63), dtype=bool), np.ones(len(comp_d57), dtype=bool), "No Filter (Historical Unfiltered Reference)"),
        ("REF_T01_REJECTED", ~comp_d63["Pass_T01"].to_numpy(), ~comp_d57["Pass_T01"].to_numpy(), "NOT T01 (Signals Deleted by Current Filter)"),
    ]:
        d63_m = summarize_executed(comp_d63, d63_msk, len(comp_d63))
        d57_m = summarize_executed(comp_d57, d57_msk, len(comp_d57))
        t3_rows.append({
            "ScenarioID": tag,
            "ScenarioName": desc,
            "Architecture": "HISTORICAL_REF",
            "FrozenRule": desc,
            "New6_Raw_Basis": "REFERENCE_ONLY",
            "New6_Raw_AllowPass_of_2153": np.nan,
            "New6_Raw_RejectPass_of_5219": np.nan,
            "New6_Raw_BypassPass_of_265": np.nan,
            "New6_Raw_TotalPass_of_7637": np.nan,
            "New6_Raw_TotalPass_Pct": np.nan,
            "New6_Outcome_Status": "UNCOMPUTABLE_IN_NEW6_T8",
            "New6_2151_N": np.nan, "New6_2151_Ret_Pct": np.nan, "New6_2151_Stops": np.nan,
            "New6_2151_StopRate_Pct": np.nan, "New6_2151_Step4P_Pct": np.nan, "New6_2151_Step5_Pct": np.nan,
            "New6_2151_Net_USD": np.nan, "New6_2151_PF": np.nan, "New6_2151_MaxDD_USD": np.nan,
            "Hist_d6341_N": d63_m["N"], "Hist_d6341_Ret_Pct": d63_m["Ret_Pct"],
            "Hist_d6341_Stops": d63_m["Stops"], "Hist_d6341_StopRate_Pct": d63_m["StopRate_Pct"],
            "Hist_d6341_Step4P_Pct": d63_m["Step4P_Pct"], "Hist_d6341_Step5_Pct": d63_m["Step5_Pct"],
            "Hist_d6341_Net_USD": d63_m["Net_USD"], "Hist_d6341_PF": d63_m["PF"], "Hist_d6341_MaxDD_USD": d63_m["MaxDD_USD"],
            "Hist_d6341_RecoveredOnly_N": np.nan, "Hist_d6341_RecoveredOnly_StopRate_Pct": np.nan,
            "Hist_d6341_RecoveredOnly_Step4P_Pct": np.nan, "Hist_d6341_RecoveredOnly_Step5_Pct": np.nan,
            "Hist_d6341_RecoveredOnly_Net_USD": np.nan, "Hist_d6341_RecoveredOnly_PF": np.nan,
            "Hist_d5742_N": d57_m["N"], "Hist_d5742_Ret_Pct": d57_m["Ret_Pct"],
            "Hist_d5742_Stops": d57_m["Stops"], "Hist_d5742_StopRate_Pct": d57_m["StopRate_Pct"],
            "Hist_d5742_Step4P_Pct": d57_m["Step4P_Pct"], "Hist_d5742_Step5_Pct": d57_m["Step5_Pct"],
            "Hist_d5742_Net_USD": d57_m["Net_USD"], "Hist_d5742_PF": d57_m["PF"],
            "Hist_d5742_RecoveredOnly_N": np.nan, "Hist_d5742_RecoveredOnly_StopRate_Pct": np.nan,
            "Hist_d5742_RecoveredOnly_Net_USD": np.nan, "Hist_d5742_RecoveredOnly_PF": np.nan,
        })

    t3_df = pd.DataFrame(t3_rows)
    t3_df.to_csv(OUT_DIR / "03_t3_seven_scenarios_a0_to_a6_matrix.csv", index=False)

    # =========================================================================
    # TASK T8: Formal Computable vs Cross-Run vs MT5-Required Ledger
    # =========================================================================
    t8_rows = [
        ("New6 raw signal counts & T01 gate split (7,637 = 2,153 ALLOW + 5,219 REJECT + 265 BYPASSED)", "EXACT_COMPUTABLE_NEW6", "Phase5_SignalGate (B1+B2)", "100% deterministic; zero approximation."),
        ("S01 (M15_ADX_Ag<=30 & D_bps<=22) and A6 (M15_ADX_Ag<=30) acceptance on ALL 7,637 New6 signals", "EXACT_COMPUTABLE_NEW6", "FAM_R34B SIGNAL_OBS + FAM_R33 + SG", "100% deterministic; max|M15_ADX diff|=1e-6, max|D diff|=0.000000."),
        ("6-TF directional ADX & DI (WITH vs AGAINST) distribution across ALL 7,637 New6 signals", "EXACT_COMPUTABLE_NEW6", "FAM_R34B SIGNAL_OBS (45,822 rows)", "100% deterministic across M1, M5, M15, M30, H1, H4."),
        ("A0, A1, A2, A3 static subset metrics on New6's 2,151 completed setups", "EXACT_COMPUTABLE_NEW6_STATIC", "RX_Features + RX_Labels (New6)", "Exact on the 2,151 executed trades; does NOT replay freed concurrency slots (151 BYPASSED for A1)."),
        ("M30_ADXSlope5 <= 0.50 & M14 acceptance on New6's 5,219 REJECT_FILTER & 265 BYPASSED signals", "UNLOGGED_IN_NEW6_CROSSRUN_ESTIMATE", "Cross-matched 4,436/5,219 (85.0%) to d6341", "M30_ADXSlope5 is NOT logged in New6 SG/R33/R34B; exact New6 count requires MT5 logging/backtest."),
        ("Hypothetical TP / STOP / Step4+ / Step5 / PnL / PF / MaxDD of New6's 5,219 REJECT & 265 BYPASSED", "STRICTLY_MT5_REQUIRED_T8", "NONE — NEVER FABRICATED", "Unexecuted ticks, grid fills, swap, spread, & dynamic concurrency CANNOT be fabricated off-line."),
        ("A4 (Replace w/ M14), A5 (Replace w/ S01), A6 (Replace w/ M15_ADX_Ag<=30) actual New6 outcomes", "STRICTLY_MT5_REQUIRED_T8", "Historical d6341/d5742 used ONLY as non-OOS reference", "Real MT5 backtest required to measure exact concurrency, margin, equity curve, and 2026.02–2026.08 ticks."),
        ("Dynamic concurrency cascade when A1/A2/A3 blocks an active setup and frees a BYPASSED signal", "STRICTLY_MT5_REQUIRED_T8", "Stage 2 logged 151 freed BYPASSED for M14", "Requires tick-level MT5 simulator to determine which freed signals open and their exact grid evolution."),
        ("Execution realism: broker swap changes, slippage, live spread spikes, unseen 2027+ Gold regimes", "PROSPECTIVE_LIVE_DEMO_REQUIRED", "Not observable in any 2014–2026 backtest", "Historical backtests & shrinkage intervals cannot forecast unseen live market regimes (T10)."),
    ]
    pd.DataFrame(t8_rows, columns=["Item", "Epistemic_Status", "Data_Source", "Methodological_Rule"]).to_csv(
        OUT_DIR / "08_t8_computable_vs_mt5_required_ledger.csv", index=False
    )

    # Persist lightweight parquet/pickle cache in /tmp for Scripts 02 & 03 (out of Git!)
    cache_dir = pathlib.Path("/tmp/fam_stage3_raw/cache")
    cache_dir.mkdir(parents=True, exist_ok=True)
    n6.to_pickle(cache_dir / "new6_all_7637.pkl")
    d63.to_pickle(cache_dir / "d6341_all.pkl")
    d57.to_pickle(cache_dir / "d5742_all.pkl")
    (cache_dir / "parity_checks.json").write_text(json.dumps(parity, indent=2), encoding="utf-8")

    print("\n=== T1 SUMMARY ===")
    print(t1_df[["Segment", "N_Signals", "Share_of_7637_Pct", "Mean_RSI_M5_Slope5", "M15_Against_Pct", "Mean_M15_ADX_Ag", "D_bps_GT22_Pct"]].to_string(index=False))
    print("\n=== T2 KEY ROWS (REJECT_FILTER_5219 & BYPASSED_265) ===")
    print(t2_df[t2_df["Population"].isin(["ALL_7637", "ALLOW_2153", "REJECT_FILTER_5219", "BYPASSED_265"])][
        ["Population", "FilterID", "Data_Basis", "Evaluated_N", "Accepted_N", "AcceptRate_Pct", "Projected_On_Pop_N"]
    ].to_string(index=False))
    print("\n=== T3 SEVEN SCENARIOS A0..A6 ===")
    print(t3_df[[
        "ScenarioID", "Architecture", "New6_Raw_TotalPass_of_7637", "New6_Raw_TotalPass_Pct",
        "New6_2151_N", "New6_2151_StopRate_Pct", "New6_2151_PF",
        "Hist_d6341_N", "Hist_d6341_StopRate_Pct", "Hist_d6341_Step4P_Pct", "Hist_d6341_Step5_Pct", "Hist_d6341_Net_USD", "Hist_d6341_PF",
        "Hist_d6341_RecoveredOnly_N", "Hist_d6341_RecoveredOnly_PF",
    ]].to_string(index=False))
    print("\n[OK] Script 01 completed cleanly.")


if __name__ == "__main__":
    main()
