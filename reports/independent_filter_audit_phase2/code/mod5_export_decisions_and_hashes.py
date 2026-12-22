#!/usr/bin/env python3
"""Module 5: Per-Trade Selection/Exclusion Ledger, Yearly Comparison & SHA-256 Manifest.

Generates:
  - 14_yearly_comparison_2014_2025.csv (Section 6.6)
  - 15_trade_decisions_5742_setups.csv (Sections 6.4 & 6.5: all 5,742 setups with exact reason codes)
  - 16_rejected_signals_1311_concurrency.csv (Sections 6.4 & 6.5: all 1,311 rejected signals & unlocked flags)
  - 17_checksums_sha256.csv + SHA256SUMS.txt (Section 6.8)
"""
from __future__ import annotations

import pathlib
from typing import Dict, List

import numpy as np
import pandas as pd

from common_data import eval_filter_metrics, get_named_filter_masks, sha256_file


def export_yearly_comparison(df: pd.DataFrame, u3_mask: pd.Series, out_dir: pathlib.Path) -> pd.DataFrame:
    masks = get_named_filter_masks(df)
    rule_list = [
        ("Base", masks["Baseline"]),
        ("A0", masks["A0_D_1_3"]),
        ("H", masks["H_D_and_H1_gt_0"]),
        ("H5", masks["H_str_D_and_H1_ge_5"]),
        ("PhysH5", masks["Phys_H5_Dbps6_D3_H1ge5"]),
        ("A", masks["A_D_and_RSI10_or_H1"]),
        ("B", masks["B_FilterB_Proposed"]),
        ("WF3Way", u3_mask),
    ]
    slices = [(str(y), df["Year"] == y) for y in range(2014, 2026)] + [
        ("2014-2018", df["Year"] <= 2018),
        ("2019-2024", (df["Year"] >= 2019) & (df["Year"] <= 2024)),
        ("2019-2025", df["Year"] >= 2019),
        ("TOTAL_12Y", pd.Series(True, index=df.index)),
    ]
    rows = []
    for period, pmask in slices:
        row: Dict[str, object] = {
            "Period": period,
            "MedianGoldUSD": round(float(df.loc[pmask, "Price"].median()), 1),
            "Median_D_USD": round(float(df.loc[pmask, "D"].median()), 3),
        }
        for tag, rmask in rule_list:
            m = pmask & rmask
            if tag == "WF3Way" and period in ("2014", "2015", "2016", "2017", "2018", "2014-2018"):
                row[f"{tag}_N"] = np.nan; row[f"{tag}_S4Pct"] = np.nan; row[f"{tag}_S5Pct"] = np.nan
                row[f"{tag}_Stop"] = np.nan; row[f"{tag}_NetUSD"] = np.nan
                continue
            met = eval_filter_metrics(df[m])
            row[f"{tag}_N"] = met["N"]
            row[f"{tag}_S4Pct"] = met["S4Pct"]
            row[f"{tag}_S5Pct"] = met["S5Pct"]
            row[f"{tag}_Stop"] = met["Stop"]
            row[f"{tag}_NetUSD"] = met["NetUSD"]
        rows.append(row)
    res = pd.DataFrame(rows)
    res.to_csv(out_dir / "14_yearly_comparison_2014_2025.csv", index=False)
    return res


def export_trade_decisions(df: pd.DataFrame, u3_mask: pd.Series, rej_df: pd.DataFrame, out_dir: pathlib.Path) -> None:
    masks = get_named_filter_masks(df)

    def build_reason_B(row) -> str:
        fails = []
        if row["D"] < 1.0:
            fails.append("FAIL_D_LT_1.00")
        elif row["D"] >= 3.0:
            fails.append("FAIL_D_GE_3.00")
        rsi_ok = pd.notna(row["RSISpread_abs"]) and row["RSISpread_abs"] >= 10.0
        h1_ok = bool(row["H1_Valid_Bool"]) and pd.notna(row["H1_DI_Signed"]) and row["H1_DI_Signed"] > 0.0
        if not (rsi_ok or h1_ok):
            if not bool(row["H1_Valid_Bool"]):
                fails.append("FAIL_NO_RSI10_AND_H1_WARMUP_INVALID")
            else:
                fails.append("FAIL_NO_RSI10_OR_H1DI_GT_0")
        if pd.isna(row["RSILag3_int"]) or int(row["RSILag3_int"]) != 0:
            fails.append(f"FAIL_RSILAG3_EQ_{row['RSILag3_int']}")
        return "SELECTED" if not fails else "|".join(fails)

    def build_reason_H5(row) -> str:
        fails = []
        if row["D"] < 1.0:
            fails.append("FAIL_D_LT_1.00")
        elif row["D"] >= 3.0:
            fails.append("FAIL_D_GE_3.00")
        if not bool(row["H1_Valid_Bool"]):
            fails.append("FAIL_H1_WARMUP_INVALID")
        elif pd.isna(row["H1_DI_Signed"]) or row["H1_DI_Signed"] < 5.0:
            fails.append("FAIL_H1_DI_LT_5.0")
        return "SELECTED" if not fails else "|".join(fails)

    def build_reason_PhysH5(row) -> str:
        fails = []
        if pd.isna(row["D_bps"]) or row["D_bps"] < 6.0:
            fails.append("FAIL_DBPS_LT_6.0")
        if row["D"] >= 3.0:
            fails.append("FAIL_D_GE_3.00")
        if not bool(row["H1_Valid_Bool"]):
            fails.append("FAIL_H1_WARMUP_INVALID")
        elif pd.isna(row["H1_DI_Signed"]) or row["H1_DI_Signed"] < 5.0:
            fails.append("FAIL_H1_DI_LT_5.0")
        return "SELECTED" if not fails else "|".join(fails)

    out = pd.DataFrame({
        "SetupID": df["SetupID"].astype(int),
        "SignalID": df["SignalID"],
        "Direction": df["Direction"],
        "Step1FillTime": df["Step1FillTime_lab"],
        "CloseTime": df["CloseTime"],
        "Year": df["Year"],
        "Quarter": df["Quarter"],
        "EntryPrice": np.round(df["Price"], 2),
        "D_USD": np.round(df["D"], 4),
        "D_bps": np.round(df["D_bps"], 2),
        "SpreadToD": np.round(df["SpreadToD"], 4),
        "RSISpread_abs": np.round(df["RSISpread_abs"], 4),
        "RSILag3": df["RSILag3_int"],
        "H1_Valid": df["H1_Valid_Bool"].astype(int),
        "H1_DI_Signed": np.round(df["H1_DI_Signed"], 4),
        "Gann_Aligned_Count": df["Gann_Aligned_Count"],
        "MaxStep": df["MaxStep_int"],
        "FinalEvent": df["FinalEvent"],
        "IsStep4": df["IsStep4"].astype(int),
        "IsStep5": df["IsStep5"].astype(int),
        "IsStop": df["IsStop"].astype(int),
        "NetPnL_True": np.round(df["NetPnL_True"], 2),
        "MaxDDMoney": np.round(df["MaxDDMoney_num"], 2),
        "MarketEdge_bps_60m": np.round(df["bps_60m"], 2),
        "Pass_A0_D13": masks["A0_D_1_3"].astype(int),
        "Pass_H_D13_H1gt0": masks["H_D_and_H1_gt_0"].astype(int),
        "Pass_H5_D13_H1ge5": masks["H_str_D_and_H1_ge_5"].astype(int),
        "Pass_PhysH5_Dbps6_D3_H1ge5": masks["Phys_H5_Dbps6_D3_H1ge5"].astype(int),
        "Pass_A_D13_RSI10orH1": masks["A_D_and_RSI10_or_H1"].astype(int),
        "Pass_B_FilterB": masks["B_FilterB_Proposed"].astype(int),
        "Pass_Unified3WayWF_19_25": u3_mask.astype(int),
        "Reason_FilterB": df.apply(build_reason_B, axis=1),
        "Reason_H5": df.apply(build_reason_H5, axis=1),
        "Reason_PhysH5": df.apply(build_reason_PhysH5, axis=1),
    })
    out.to_csv(out_dir / "15_trade_decisions_5742_setups.csv", index=False)

    # Export all 1,311 rejected signals with blocking owner SetupID & unlocked flags
    rej_cols = [
        "SignalID", "ConfirmationTime", "ConfirmationAvailableTime", "Side", "RejectionReason",
        "BlockingSetupID", "BlockingOpenTime", "BlockingCloseTime",
        "D_raw_est", "D_bps_est", "RSISpread_abs", "RSILag3_int", "H1_Valid_est", "H1_DI_est",
        "Unlocked_A0_D_1_3", "Unlocked_H_D_and_H1_gt_0", "Unlocked_H_str_D_and_H1_ge_5",
        "Unlocked_Phys_H5_Dbps6_D3_H1ge5", "Unlocked_A_D_and_RSI10_or_H1", "Unlocked_B_FilterB_Proposed",
        "bps_5m", "bps_15m", "bps_30m", "bps_60m", "bps_120m", "bps_240m",
    ]
    rej_out = rej_df[[c for c in rej_cols if c in rej_df.columns]].copy()
    for c in ["D_raw_est", "D_bps_est", "RSISpread_abs", "H1_DI_est", "bps_5m", "bps_15m", "bps_30m", "bps_60m", "bps_120m", "bps_240m"]:
        if c in rej_out.columns:
            rej_out[c] = np.round(pd.to_numeric(rej_out[c], errors="coerce"), 4)
    rej_out.to_csv(out_dir / "16_rejected_signals_1311_concurrency.csv", index=False)


def export_sha256_manifest(
    input_files: List[tuple[str, pathlib.Path]],
    package_root: pathlib.Path,
    out_dir: pathlib.Path,
) -> pd.DataFrame:
    rows = []
    for role, p in input_files:
        if p is not None and p.exists():
            rows.append({
                "Category": "INPUT_RAW",
                "Role": role,
                "Filename": p.name,
                "SizeBytes": p.stat().st_size,
                "SHA256": sha256_file(p),
            })
    for sub_dir, cat in [(package_root / "code", "CODE"), (out_dir, "OUTPUT_CSV")]:
        if not sub_dir.exists():
            continue
        for p in sorted(sub_dir.iterdir()):
            if p.is_file() and p.name != "17_checksums_sha256.csv" and not p.name.startswith("_cache"):
                rows.append({
                    "Category": cat,
                    "Role": p.relative_to(package_root).as_posix(),
                    "Filename": p.name,
                    "SizeBytes": p.stat().st_size,
                    "SHA256": sha256_file(p),
                })
    # Also hash markdown reports if present
    for md in sorted(package_root.glob("*.md")):
        rows.append({
            "Category": "REPORT_MD",
            "Role": md.name,
            "Filename": md.name,
            "SizeBytes": md.stat().st_size,
            "SHA256": sha256_file(md),
        })
    chk = pd.DataFrame(rows)
    chk.to_csv(out_dir / "17_checksums_sha256.csv", index=False)

    # Also write standard SHA256SUMS.txt at package root
    with open(package_root / "SHA256SUMS.txt", "w", encoding="utf-8") as fh:
        for _, r in chk.iterrows():
            fh.write(f"{r['SHA256']}  [{r['Category']}] {r['Role']} ({r['SizeBytes']} bytes)\n")
    return chk
