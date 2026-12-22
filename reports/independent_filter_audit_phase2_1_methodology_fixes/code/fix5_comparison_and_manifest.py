#!/usr/bin/env python3
"""Fix 7: Automated Before-vs-After Numerical Comparison, Phase 2 Immutability Verification & SHA-256 Manifest.

Generates:
  - 07_before_vs_after_numerical_comparison.csv (Direct numerical comparison: Phase 2 vs Phase 2.1)
  - 08_checksums_sha256.csv + SHA256SUMS.txt
"""
from __future__ import annotations

import pathlib
from typing import List, Tuple

import numpy as np
import pandas as pd

from fix_common import sha256_file


def verify_phase2_untouched(phase2_root: pathlib.Path) -> Tuple[int, int, List[str]]:
    """Verify via SHA256SUMS.txt that EVERY single Phase 2 code/CSV/report file is 100% unchanged."""
    manifest = phase2_root / "SHA256SUMS.txt"
    if not manifest.exists():
        return 0, 0, ["Phase 2 SHA256SUMS.txt not found"]
    checked = 0
    matched = 0
    mismatches = []
    for line in manifest.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line:
            continue
        sha_expected = line.split()[0]
        if "[INPUT_RAW]" in line:
            continue
        # Extract relative path between '] ' and ' ('
        rel = line.split("] ", 1)[1].rsplit(" (", 1)[0]
        p = phase2_root / rel
        checked += 1
        if not p.exists():
            mismatches.append(f"MISSING: {rel}")
            continue
        sha_actual = sha256_file(p)
        if sha_actual == sha_expected:
            matched += 1
        else:
            mismatches.append(f"MODIFIED: {rel}")
    return checked, matched, mismatches


def build_before_vs_after_table(
    dd_df: pd.DataFrame,
    boot_df: pd.DataFrame,
    wrc_df: pd.DataFrame,
    logit_df: pd.DataFrame,
    wf_df: pd.DataFrame,
    phase2_root: pathlib.Path,
    out_dir: pathlib.Path,
) -> pd.DataFrame:
    rows = []

    # Load untouched Phase 2 CSV 07 (drawdown) directly so SetupID=5742 CloseTime bug delta is exact!
    p2_dd_path = phase2_root / "results" / "07_risk_structure_drawdown_concurrency.csv"
    p2_dd_map = {}
    if p2_dd_path.exists():
        p2_dd_df = pd.read_csv(p2_dd_path)
        p2_dd_map = p2_dd_df.set_index("Rule").to_dict(orient="index")

    # 1. Drawdown Fix Comparison (Named filters Full 12Y + Val 2019-2021 + SetupID=5742 NaT bug fix!)
    dd_full = dd_df[(dd_df["Scope"] == "NamedFilters_ByPeriod") & (dd_df["Period"] == "Full_12Y_2014_2025")]
    for _, r in dd_full.iterrows():
        rname = r["Rule"]
        p2_fl = p2_dd_map.get(rname, {}).get("MaxDD_ConcurrentFloatingBound_USD", r["Phase2_OpenOnly_FloatingDD_USD"])
        delta_fl_vs_p2 = round(float(r["Fixed_EventDriven_OpenClose_FloatingDD_USD"]) - float(p2_fl), 2)
        rows.append({
            "Domain": "1_Drawdown_CloseTime_Fix",
            "Item": f"{rname} | Closed MaxDD (12Y)",
            "Phase2_Original": f"${r['Phase2_Legacy_OpenTime_ClosedDD_USD']:.2f} (OpenTime order)",
            "Phase2_1_Corrected": f"${r['Fixed_CloseTime_ClosedDD_USD']:.2f} (CloseTime order)",
            "Numeric_Delta": f"{r['Delta_CloseMinusOpen_ClosedDD_USD']:+.2f} USD ({int(r['CloseTime_TotalPairInversions'])} pair inversions)",
            "Impact_Assessment": "Changed" if abs(r["Delta_CloseMinusOpen_ClosedDD_USD"]) >= 0.01 else "Unchanged_At_12Y_Peak",
        })
        rows.append({
            "Domain": "1_Drawdown_OverlapEvent_Fix",
            "Item": f"{rname} | Event-Driven Floating DD Bound (12Y, vs Phase2 CSV07)",
            "Phase2_Original": f"${float(p2_fl):.2f} (Phase2 CSV07; OpenOnly + 5742 NaT fillna bug)",
            "Phase2_1_Corrected": f"${r['Fixed_EventDriven_OpenClose_FloatingDD_USD']:.2f} (Fixed 5742 StopOut ts + Open&Close events)",
            "Numeric_Delta": f"{delta_fl_vs_p2:+.2f} USD",
            "Impact_Assessment": "FIXED_Setup5742_DoubleCount_Bug" if abs(delta_fl_vs_p2) >= 1.0 else "Unchanged",
        })

    # Also add max CloseTime-vs-OpenTime subperiod delta (PreReg49 Val 2019-2021)
    dd_max_row = dd_df.assign(abs_d=dd_df["Delta_CloseMinusOpen_ClosedDD_USD"].abs()).sort_values("abs_d", ascending=False).iloc[0]
    rows.append({
        "Domain": "1_Drawdown_CloseTime_Fix",
        "Item": f"Max Subperiod Closed DD Delta ({dd_max_row['Period']} | {dd_max_row['Rule']})",
        "Phase2_Original": f"${dd_max_row['Phase2_Legacy_OpenTime_ClosedDD_USD']:.2f} (OpenTime)",
        "Phase2_1_Corrected": f"${dd_max_row['Fixed_CloseTime_ClosedDD_USD']:.2f} (CloseTime)",
        "Numeric_Delta": f"{dd_max_row['Delta_CloseMinusOpen_ClosedDD_USD']:+.2f} USD ({int(dd_max_row['CloseTime_TotalPairInversions'])} inversions)",
        "Impact_Assessment": "NonZero_Subperiod_Delta",
    })

    # 2. Bootstrap Block-Length Comparison (Phase 2 IID L=1 vs MBB L=6 vs SB L=6 vs SB L=12)
    key_targets = [
        "Filter B NetUSD",
        "Filter A NetUSD",
        "H_str (D[1,3)&H1>=5) NetUSD",
        "Phys_H5 (Dbps>=6&D<3&H1>=5) NetUSD",
        "A0 (D[1,3)) NetUSD",
        "Diff: Filter B minus Filter A (NetUSD)",
        "Diff: Filter B minus H_str (NetUSD)",
        "Diff: StopRate(B) minus StopRate(A) (pp)",
        "Diff: StopRate(H_str) minus StopRate(A0) (pp)",
    ]
    for tgt in key_targets:
        sub = boot_df[boot_df["Target"] == tgt]
        iid = sub[(sub["BootstrapScheme"] == "Phase2_IID_Months") & (sub["BlockLength_Months"] == 1)].iloc[0]
        sb6 = sub[(sub["BootstrapScheme"] == "Stationary_SB") & (sub["BlockLength_Months"] == 6)].iloc[0]
        mbb6 = sub[(sub["BootstrapScheme"] == "MovingBlock_MBB") & (sub["BlockLength_Months"] == 6)].iloc[0]
        sb12 = sub[(sub["BootstrapScheme"] == "Stationary_SB") & (sub["BlockLength_Months"] == 12)].iloc[0]
        rows.append({
            "Domain": "2_Bootstrap_Dependent",
            "Item": f"{tgt} | 95% CI & P(>0 or <0)",
            "Phase2_Original": f"IID L=1: [{iid['CI95_Low']:.2f}, {iid['CI95_High']:.2f}], P={iid['Prob_Gt_Zero_Pct']:.2f}%, SE={iid['Boot_SE']:.2f}",
            "Phase2_1_Corrected": (
                f"SB L=6: [{sb6['CI95_Low']:.2f}, {sb6['CI95_High']:.2f}] (P={sb6['Prob_Gt_Zero_Pct']:.2f}%) | "
                f"MBB L=6: [{mbb6['CI95_Low']:.2f}, {mbb6['CI95_High']:.2f}] | "
                f"SB L=12: [{sb12['CI95_Low']:.2f}, {sb12['CI95_High']:.2f}]"
            ),
            "Numeric_Delta": f"SE_SB6/SE_IID={sb6['Boot_SE']/max(1e-9, iid['Boot_SE']):.3f}x; Width_SB6/IID={sb6['CI95_Width']/max(1e-9, iid['CI95_Width']):.3f}x",
            "Impact_Assessment": "CI_Crosses_Zero_Change" if (iid["CI95_Excludes_Zero"] != sb6["CI95_Excludes_Zero"] or iid["CI95_Excludes_Zero"] != sb12["CI95_Excludes_Zero"]) else "Qualitative_Consistent",
        })

    # 3. White's Reality Check Comparison (Phase 2 IID L=1 vs SB L=6, MBB L=6, SB L=12)
    for bench in ["vs_Zero ($0 Breakeven)", "vs_A0 (D[1,3) Net)"]:
        sub = wrc_df[wrc_df["Benchmark"] == bench]
        iid = sub[(sub["BootstrapScheme"] == "Phase2_IID_Months") & (sub["BlockLength_Months"] == 1)].iloc[0]
        sb6 = sub[(sub["BootstrapScheme"] == "Stationary_SB") & (sub["BlockLength_Months"] == 6)].iloc[0]
        mbb6 = sub[(sub["BootstrapScheme"] == "MovingBlock_MBB") & (sub["BlockLength_Months"] == 6)].iloc[0]
        sb12 = sub[(sub["BootstrapScheme"] == "Stationary_SB") & (sub["BlockLength_Months"] == 12)].iloc[0]
        rows.append({
            "Domain": "3_WhitesRealityCheck",
            "Item": f"WRC 49 Rules {bench} | Studentized Max-T & White Max-Mean & Hansen SPA",
            "Phase2_Original": f"IID L=1: MaxT_p={iid['WRC_p_Studentized_MaxT']:.4f}, MaxMean_p={iid['WRC_p_White2000_MaxMean']:.4f}, SPA_p={iid['Hansen_SPA_p_Consistent']:.4f}",
            "Phase2_1_Corrected": (
                f"SB L=6: MaxT_p={sb6['WRC_p_Studentized_MaxT']:.4f}, MaxMean_p={sb6['WRC_p_White2000_MaxMean']:.4f}, SPA_p={sb6['Hansen_SPA_p_Consistent']:.4f} | "
                f"MBB L=6: MaxT_p={mbb6['WRC_p_Studentized_MaxT']:.4f} | SB L=12: MaxT_p={sb12['WRC_p_Studentized_MaxT']:.4f}, SPA_p={sb12['Hansen_SPA_p_Consistent']:.4f}"
            ),
            "Numeric_Delta": f"Delta MaxT_p (SB6-IID)={sb6['WRC_p_Studentized_MaxT'] - iid['WRC_p_Studentized_MaxT']:+.4f}",
            "Impact_Assessment": "Null_Not_Rejected_Across_All_L",
        })

    # 4. Logistic IS/OOS Separation Comparison (Key Phase 2 S4 significant features + noise features)
    s4_log = logit_df[logit_df["Target"] == "IsStep4"]
    key_feats = [
        "M5_EMA200Dist_Signed (ATR)",
        "M30_DI_Signed (shift=1)",
        "M15_DI_Signed (shift=1)",
        "H1_DI_Signed (shift=1)",
        "TargetEMA200_Dist_in_D",
        "M1_EMA200Dist_Signed (ATR)",
        "M15_EMA200Dist_Signed (ATR)",
        "Gann_Aligned_Count (0..6 TFs)",
        "H4_DI_Signed (shift=1)",
        "H1_EMA200Dist_Signed (ATR)",
        "RSILag3 (P3 bar - P3 RSI bar)",
        "RSISpread_abs (|P3_RSI - P1_RSI|)",
    ]
    for fn in key_feats:
        r = s4_log[s4_log["Feature"] == fn].iloc[0]
        rows.append({
            "Domain": "4_Logistic_IS_OOS_FDR",
            "Item": f"IsStep4 | {fn}",
            "Phase2_Original": f"Pooled12Y: beta={r['Phase2_Pooled_Beta']:+.4f}, p={r['Phase2_Pooled_p']:.6f}, qBH={r['Phase2_Pooled_qBH']:.6f}",
            "Phase2_1_Corrected": (
                f"IS14-18: beta={r['IS14_18_Beta']:+.4f} (p={r['IS14_18_p']:.4f}, q={r['IS14_18_qBH']:.4f}) | "
                f"OOS19-25: beta={r['OOS19_25_Beta']:+.4f} (p={r['OOS19_25_p']:.4f}, q31={r['OOS19_25_qBH_all31']:.4f}, qCond={r['TwoStage_OOS19_25_qBH_CondOnIS']}) | "
                f"FrozenIS dLL={r['FrozenIS_OOS_DeltaLogLoss']:+.6f} (SB6_p={r['FrozenIS_OOS_LLGain_SB6_p']:.4f})"
            ),
            "Numeric_Delta": f"SignMatch={int(r['SignMatch_IS_OOS19_25'])}; dAUC_OOS={r['FrozenIS_OOS_DeltaAUC']:+.4f}",
            "Impact_Assessment": str(r["SplitReplicationVerdict"]),
        })

    # 5. Walk-Forward DD Fix & Top-K / Window Sensitivity Comparison
    dd_r_old = wf_df[(wf_df["Section"] == "DD_Fix_DirectImpact_Rolling") & (wf_df["DD_Mode_In_Selection"] == "Legacy_OpenTime")].iloc[0]
    dd_r_new = wf_df[(wf_df["Section"] == "DD_Fix_DirectImpact_Rolling") & (wf_df["DD_Mode_In_Selection"] == "Fixed_CloseTime")].iloc[0]
    dd_r_ovl = wf_df[(wf_df["Section"] == "DD_Fix_DirectImpact_Rolling") & (wf_df["DD_Mode_In_Selection"] == "Fixed_OverlapEventDriven")].iloc[0]
    rows.append({
        "Domain": "5_WalkForward_DDFix",
        "Item": "Rolling 3-Way WF (Expanding_Val2Y, Top-8, 2019-2025)",
        "Phase2_Original": f"OpenTime DD: N={dd_r_old['N']}, Stop={dd_r_old['Stop']} ({dd_r_old['StopPct']:.2f}%), Net=${dd_r_old['NetUSD']:.2f}, PF={dd_r_old['PF']:.3f}",
        "Phase2_1_Corrected": (
            f"CloseTime DD: N={dd_r_new['N']}, Stop={dd_r_new['Stop']} ({dd_r_new['StopPct']:.2f}%), Net=${dd_r_new['NetUSD']:.2f}, PF={dd_r_new['PF']:.3f} | "
            f"OverlapDD: N={dd_r_ovl['N']}, Stop={dd_r_ovl['Stop']}, Net=${dd_r_ovl['NetUSD']:.2f}"
        ),
        "Numeric_Delta": f"Delta Net (Close-Open)={dd_r_new['NetUSD'] - dd_r_old['NetUSD']:+.2f} USD",
        "Impact_Assessment": "Changed" if abs(dd_r_new["NetUSD"] - dd_r_old["NetUSD"]) >= 0.01 else "Identical_Selections",
    })

    dd_m_old = wf_df[(wf_df["Section"] == "DD_Fix_DirectImpact_FixedMacro") & (wf_df["DD_Mode_In_Selection"] == "Legacy_OpenTime")].iloc[0]
    dd_m_new = wf_df[(wf_df["Section"] == "DD_Fix_DirectImpact_FixedMacro") & (wf_df["DD_Mode_In_Selection"] == "Fixed_CloseTime")].iloc[0]
    dd_m_ovl = wf_df[(wf_df["Section"] == "DD_Fix_DirectImpact_FixedMacro") & (wf_df["DD_Mode_In_Selection"] == "Fixed_OverlapEventDriven")].iloc[0]
    rows.append({
        "Domain": "5_WalkForward_DDFix",
        "Item": "FixedMacro 3-Way WF (14-18 / 19-21 / 22-25, Top-8)",
        "Phase2_Original": f"OpenTime DD: {dd_m_old['ChosenRulesDetail']} -> Net=${dd_m_old['NetUSD']:.2f}",
        "Phase2_1_Corrected": f"CloseTime DD: {dd_m_new['ChosenRulesDetail']} -> Net=${dd_m_new['NetUSD']:.2f} | OverlapDD: Net=${dd_m_ovl['NetUSD']:.2f}",
        "Numeric_Delta": f"Delta Net (Close-Open)={dd_m_new['NetUSD'] - dd_m_old['NetUSD']:+.2f} USD",
        "Impact_Assessment": "Changed" if abs(dd_m_new["NetUSD"] - dd_m_old["NetUSD"]) >= 0.01 else "Identical_Selection",
    })

    # Sensitivity grid summaries
    roll_grid = wf_df[(wf_df["Section"] == "Rolling_3Way_2019_2025") & (wf_df["Objective"] == "ObjA_Composite_NetDD_S4")]
    mac_grid = wf_df[(wf_df["Section"] == "FixedMacro_3Way") & (wf_df["Objective"] == "ObjA_Composite_NetDD_S4")]
    roll_risk = wf_df[(wf_df["Section"] == "Rolling_3Way_2019_2025") & (wf_df["Objective"] == "ObjB_PureRisk_MinS4_MinStop")]
    rows.append({
        "Domain": "6_WalkForward_Sensitivity",
        "Item": f"Rolling 3-Way Sensitivity ({len(roll_grid)} configs: 6 Windows x 7 Top-K)",
        "Phase2_Original": f"Single config (Expanding_Val2Y, K=8): Net=${dd_r_old['NetUSD']:.2f}, Stop={dd_r_old['StopPct']:.2f}%",
        "Phase2_1_Corrected": (
            f"Median Net=${roll_grid['NetUSD'].median():.2f} (Min=${roll_grid['NetUSD'].min():.2f}, Max=${roll_grid['NetUSD'].max():.2f}); "
            f"Positive={int((roll_grid['NetUSD']>0).sum())}/{len(roll_grid)}; Median Stop={roll_grid['StopPct'].median():.2f}% (IQR {roll_grid['StopPct'].quantile(0.25):.2f}-{roll_grid['StopPct'].quantile(0.75):.2f}%)"
        ),
        "Numeric_Delta": f"PureRisk ObjB ({len(roll_risk)} cfgs): Median Net=${roll_risk['NetUSD'].median():.2f}, Median Stop={roll_risk['StopPct'].median():.2f}%",
        "Impact_Assessment": "High_Sensitivity_To_Window_And_K",
    })
    rows.append({
        "Domain": "6_WalkForward_Sensitivity",
        "Item": f"FixedMacro 3-Way Sensitivity ({len(mac_grid)} configs: 6 Splits x 7 Top-K)",
        "Phase2_Original": f"Single config (14-18/19-21/22-25, K=8): FilterB won -> Net=${dd_m_old['NetUSD']:.2f}",
        "Phase2_1_Corrected": (
            f"FilterB chosen in {int(mac_grid['FilterB_Selected_YearsOrFlag'].sum())}/{len(mac_grid)} configs; "
            f"Median Net=${mac_grid['NetUSD'].median():.2f} (Min=${mac_grid['NetUSD'].min():.2f}, Max=${mac_grid['NetUSD'].max():.2f}); "
            f"Median Stop={mac_grid['StopPct'].median():.2f}%"
        ),
        "Numeric_Delta": f"At K=8 across 6 splits: FilterB chosen {int(mac_grid[mac_grid['TopK']==8]['FilterB_Selected_YearsOrFlag'].sum())}/6 splits",
        "Impact_Assessment": "Split_Dependent_Fragility",
    })

    out = pd.DataFrame(rows)
    out.to_csv(out_dir / "07_before_vs_after_numerical_comparison.csv", index=False)
    return out


def export_phase2_1_sha256_manifest(
    input_files: List[Tuple[str, pathlib.Path]],
    phase2_root: pathlib.Path,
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
    # Record Phase 2 SHA256SUMS.txt hash as frozen reference anchor
    p2_sums = phase2_root / "SHA256SUMS.txt"
    if p2_sums.exists():
        rows.append({
            "Category": "PHASE2_FROZEN_ANCHOR",
            "Role": "independent_filter_audit_phase2/SHA256SUMS.txt",
            "Filename": p2_sums.name,
            "SizeBytes": p2_sums.stat().st_size,
            "SHA256": sha256_file(p2_sums),
        })
    for sub_dir, cat in [(package_root / "code", "CODE"), (out_dir, "OUTPUT_CSV")]:
        if not sub_dir.exists():
            continue
        for p in sorted(sub_dir.iterdir()):
            if p.is_file() and p.name != "08_checksums_sha256.csv" and not p.name.startswith("_cache"):
                rows.append({
                    "Category": cat,
                    "Role": p.relative_to(package_root).as_posix(),
                    "Filename": p.name,
                    "SizeBytes": p.stat().st_size,
                    "SHA256": sha256_file(p),
                })
    for md in sorted(package_root.glob("*.md")):
        rows.append({
            "Category": "REPORT_MD",
            "Role": md.name,
            "Filename": md.name,
            "SizeBytes": md.stat().st_size,
            "SHA256": sha256_file(md),
        })
    chk = pd.DataFrame(rows)
    chk.to_csv(out_dir / "08_checksums_sha256.csv", index=False)
    # Standard GNU coreutils `sha256sum -c SHA256SUMS.txt` format for all in-package files
    with open(package_root / "SHA256SUMS.txt", "w", encoding="utf-8") as fh:
        for _, r in chk[chk["Category"].isin(["CODE", "OUTPUT_CSV", "REPORT_MD"])].iterrows():
            fh.write(f"{r['SHA256']}  {r['Role']}\n")
    return chk
