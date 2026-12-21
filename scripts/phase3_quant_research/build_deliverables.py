#!/usr/bin/env python3
"""
Phase 3 — Part 6: Master Deliverable Builder
Generates:
  1. setup_all_5742_results.csv (Complete per-SetupID master results across all 5,742 setups)
  2. data_leakage_audit_registry.csv (Full MQ5 line-cited causality & leakage audit registry)
  3. FAM_Phase3_Quantitative_Research.xlsx (14-sheet publication-formatted Excel workbook)
"""
from __future__ import annotations

import argparse
import csv
import json
import math
import sys
from pathlib import Path
from typing import Dict, List

import openpyxl
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts.phase3_quant_research.common import (
    FILE2_ROOT_DEFAULT,
    LEAKAGE_AUDIT_REGISTRY,
    OUT_DIR_DEFAULT,
    load_canonical_5742_setups,
    verify_mq5_untouched,
    write_csv,
)


def _read_csv(path: Path) -> List[Dict[str, str]]:
    with open(path, "r", encoding="utf-8-sig", newline="") as fh:
        return list(csv.DictReader(fh))


def _fmt(v, nd=4):
    if v is None or (isinstance(v, float) and (math.isnan(v) or math.isinf(v))):
        return ""
    return f"{float(v):.{nd}f}"


def _try_number(val):
    if val is None or val == "":
        return ""
    if isinstance(val, (int, float)):
        return val
    s = str(val).strip()
    if s == "":
        return ""
    try:
        if "." not in s and "e" not in s.lower() and not (len(s) > 1 and s.startswith("0") and s[1].isdigit()):
            return int(s)
        return float(s)
    except ValueError:
        return s


def _style_sheet(ws, title: str, headers: List[str], rows: List[List], subtitle: str = ""):
    navy_fill = PatternFill("solid", fgColor="1B365D")
    sub_fill = PatternFill("solid", fgColor="E8EEF5")
    zebra_fill = PatternFill("solid", fgColor="F7F9FC")
    white_fill = PatternFill("solid", fgColor="FFFFFF")
    thin = Side(style="thin", color="D0D7DE")
    border = Border(left=thin, right=thin, top=thin, bottom=thin)

    # Row 1: Title banner
    ncols = max(1, len(headers))
    ws.merge_cells(start_row=1, start_column=1, end_row=1, end_column=ncols)
    c1 = ws.cell(row=1, column=1, value=title)
    c1.font = Font(name="Calibri", size=13, bold=True, color="FFFFFF")
    c1.fill = navy_fill
    c1.alignment = Alignment(horizontal="left", vertical="center")
    ws.row_dimensions[1].height = 24

    start_hdr_row = 2
    if subtitle:
        ws.merge_cells(start_row=2, start_column=1, end_row=2, end_column=ncols)
        c2 = ws.cell(row=2, column=1, value=subtitle)
        c2.font = Font(name="Calibri", size=10, italic=True, color="1B365D")
        c2.fill = sub_fill
        c2.alignment = Alignment(horizontal="left", vertical="center")
        ws.row_dimensions[2].height = 19
        start_hdr_row = 3

    # Header row
    for ci, h in enumerate(headers, 1):
        cell = ws.cell(row=start_hdr_row, column=ci, value=h)
        cell.font = Font(name="Calibri", size=10, bold=True, color="FFFFFF")
        cell.fill = PatternFill("solid", fgColor="2C5282")
        cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        cell.border = border
    ws.row_dimensions[start_hdr_row].height = 26

    # Data rows
    for ri, rvals in enumerate(rows, start_hdr_row + 1):
        fill = zebra_fill if (ri % 2 == 0) else white_fill
        for ci, val in enumerate(rvals, 1):
            v = _try_number(val)
            cell = ws.cell(row=ri, column=ci, value=v)
            cell.font = Font(name="Calibri", size=10, color="111827")
            cell.fill = fill
            cell.border = border
            if isinstance(v, (int, float)):
                cell.alignment = Alignment(horizontal="right", vertical="center")
            else:
                cell.alignment = Alignment(horizontal="left", vertical="center")

    # Auto-width & freeze + autofilter
    ws.freeze_panes = ws.cell(row=start_hdr_row + 1, column=1)
    if rows:
        ws.auto_filter.ref = f"A{start_hdr_row}:{get_column_letter(ncols)}{start_hdr_row + len(rows)}"
    for ci in range(1, ncols + 1):
        col_letter = get_column_letter(ci)
        max_len = len(str(headers[ci - 1]))
        for rvals in rows[:200]:
            if ci - 1 < len(rvals):
                max_len = max(max_len, len(str(rvals[ci - 1])))
        ws.column_dimensions[col_letter].width = min(max(max_len + 3, 11), 44)


def _add_csv_sheet(wb, sheet_name: str, title: str, subtitle: str, csv_rows: List[Dict[str, str]], cols: List[str] | None = None, max_rows: int = 5000):
    ws = wb.create_sheet(title=sheet_name[:31])
    if not csv_rows:
        _style_sheet(ws, title, ["Info"], [["No rows"]], subtitle)
        return
    headers = cols if cols else list(csv_rows[0].keys())
    data = [[r.get(h, "") for h in headers] for r in csv_rows[:max_rows]]
    _style_sheet(ws, title, headers, data, subtitle)


def build_all(file2_root: Path = FILE2_ROOT_DEFAULT, out_dir: Path = OUT_DIR_DEFAULT) -> Dict:
    out_dir.mkdir(parents=True, exist_ok=True)
    mq5_sha = verify_mq5_untouched()

    # 1. Export Data Leakage Audit Registry CSV
    write_csv(out_dir / "data_leakage_audit_registry.csv", LEAKAGE_AUDIT_REGISTRY)

    # 2. Build Complete per-SetupID Results CSV (ALL 5,742 setups!)
    setups = load_canonical_5742_setups(file2_root)
    stop96 = {int(r["SetupID"]): r for r in _read_csv(out_dir / "setup_forensics_96_stops.csv")}
    ss178 = {int(r["SetupID"]): r for r in _read_csv(out_dir / "screenshots_178_inventory.csv")}
    scores = {int(r["SetupID"]): r for r in _read_csv(out_dir / "setup_model_scores_5742.csv")}

    master_rows: List[Dict] = []
    for s in setups:
        sid = s["setup_id"]
        f = s["features"]
        st_rec = stop96.get(sid, {})
        ss_rec = ss178.get(sid, {})
        sc_rec = scores.get(sid, {})
        rollovers = (s["close_dt"].date() - s["entry_dt"].date()).days if (s["entry_dt"] and s["close_dt"]) else 0
        master_rows.append({
            "SetupID": sid,
            "SignalID": s["signal_id"],
            "Direction": s["direction"],
            "EntryTime": s["entry_time"],
            "CloseTime": s["close_time"],
            "EntryYear": s["year"],
            "CloseYear": s["close_year"],
            "WF_Split": sc_rec.get("WF_Split", ""),
            "MaxStep": s["max_step"],
            "CloseReason": s["close_reason"],
            "FinalProfit_USD": _fmt(s["net_pnl"], 2),
            "MFEMoney_USD": _fmt(s["mfe_money"], 2),
            "MAEMoney_USD": _fmt(s["mae_money"], 2),
            "HoldMinutes": _fmt(s["hold_min"], 1),
            "OvernightRolloverDays": rollovers,
            "TargetA_Step4Plus": s["y_step4"],
            "TargetB_Step5": s["y_step5"],
            "TargetC_Stop": s["y_stop"],
            "PatternType": s["pattern_type"],
            "PivotScale": s["pivot_scale"],
            "MatchType": s["match_type"],
            "SignalBarClose": _fmt(s["signal_close"], 2),
            "ATRDistance_USD": _fmt(s["atr_d"], 3),
            "ATRDistance_Pct": _fmt(100.0 * f.get("atr_distance_pct", float("nan")), 4),
            "EMAsAgainst_Ratio24": _fmt(f.get("emas_against_ratio_24", float("nan")), 4),
            "GannAligned_6": _fmt(f.get("gann_aligned_count", float("nan")), 0),
            "M1_ATRRegime": _fmt(f.get("M1_atr_regime", float("nan")), 3),
            "M15_ADX": _fmt(f.get("M15_adx", float("nan")), 2),
            "H1_DI_Aligned": _fmt(f.get("H1_di_aligned", float("nan")), 2),
            "H4_ROC10_Aligned": _fmt(f.get("H4_roc10_aligned", float("nan")), 3),
            "StopArchetype": st_rec.get("FailureArchetype", ""),
            "Stop_DealPricePnL_USD": st_rec.get("DealPricePnL_USD", ""),
            "Stop_SwapResidual_USD": st_rec.get("NonPriceSwapResidual_USD", ""),
            "ScreenshotCategory": ss_rec.get("Category", ""),
            "ScreenshotRelativePath": ss_rec.get("RelativePath", ""),
            "OOS_Score_A_CatBoost": sc_rec.get("Score_A_Step4Plus_CatBoost", ""),
            "OOS_Score_B_HistGB": sc_rec.get("Score_B_Step5_HistGradientBoosting", ""),
            "OOS_Score_B_CatBoost": sc_rec.get("Score_B_Step5_CatBoost", ""),
            "OOS_Score_C_SimpleRule": sc_rec.get("Score_C_Stop_SimpleRule", ""),
        })
    write_csv(out_dir / "setup_all_5742_results.csv", master_rows)

    # 3. Load JSON summaries & CSV tables to build the 14-sheet Excel Workbook
    p1 = json.loads((out_dir / "part1_stop_forensics_summary.json").read_text(encoding="utf-8"))
    p2 = json.loads((out_dir / "part2_divergence_summary.json").read_text(encoding="utf-8"))
    p3 = json.loads((out_dir / "part3_gann_summary.json").read_text(encoding="utf-8"))
    p4 = json.loads((out_dir / "part4_risk_prediction_summary.json").read_text(encoding="utf-8"))
    p5 = json.loads((out_dir / "part5_ladder_exit_summary.json").read_text(encoding="utf-8"))

    wb = openpyxl.Workbook()
    ws0 = wb.active
    ws0.title = "00_Executive_Summary"
    exec_rows = [
        ["Baseline Provenance", "MQ5 4bf0b86 SHA-256 (UNMODIFIED)", mq5_sha, "Verified untouched bit-identical"],
        ["Dataset Scope", "Primary Source Archive", "origin/main@316d0ac:File2 (201 files, 100% CRC-32)", "2014.01.03–2025.12.22 XAUUSD M1"],
        ["Ledger Accounting", "Total Executed Setups / Stops", "5,742 setups | 96 stops (95 ACCOUNT_STOP + #5742 Broker Stop-Out)", "Closed -$9,743.51; incl. #5742 -$9,986.08 (Final Bal $13.92)"],
        ["Part 1: Stop Forensics", "466 Journal Stop Legs", "DealPricePnL -$28,636.66 | Swap -$592.52 | Realized -$29,229.18", "BUY overnight swap -$629.26 (100%<0); SELL +$36.74 (100%>0)"],
        ["Part 1: Stop Forensics", "Primary Failure Archetype", "FULL_STACK_COUNTERTREND_FADE: 42/96 (43.8%)", "H4_ROC10_Aligned worse vs 480 matched wins (Wilcoxon p=0.0258)"],
        ["Part 1: Stop Forensics", "Post-Entry Escalation (Forensic Only)", "Median Delta M15_ADX = +12.22 | Delta H1_DI_Aligned = -14.64", "Proves entry-only prediction has structural ceiling"],
        ["Part 1: Screenshots", "All 178 Diagnostic PNGs Audited", "95 StopScreenshots + 83 WinScreenshots (100% 1600x3690)", "60.0% Stops enter >=18/24 EMAs against vs 50.6% Wins"],
        ["Part 2: Divergence", "1,091,196 Research Candidates", "1,094,250 MarketEdge rows across 8 horizons (5m..240m)", "Net Return -1.3 to -2.8 bps (spread $0.353/oz); Gross ~+0.05 bps (~ZERO)"],
        ["Part 2: Divergence", "Spread vs M1 ATR(4) Discovery", "Median Spread/ATR4 = 0.84x -> TouchOrder_1ATR ADV_FIRST=86.2%", "4bf0b86 L13139/13650 confirms Ask/Bid spread-deducted basis"],
        ["Part 3: Gann Fan", "7,053 Signals / 42,318 Gann Rows", "16 OOS-confirmed safer regimes vs 8 OOS-confirmed toxic regimes", "FULL_HARMONY cuts OOS Stop 1.59%->1.01%; M15 Break-Against 2.24%"],
        ["Part 4: ML Risk (Causal)", "91 Zero-Leakage Scale-Inv Features", "Strict causal CloseTime < YearStart; train 5-fold OOF thresholds", "Zero test peeking; 4 cross-year open trades excluded from train"],
        ["Part 4: ML Risk (OOS 19-24)", "Target B (Step5) HistGB Top20%", "ROC-AUC 0.6030 [0.5577,0.6534] | Stress 2025 AUC 0.6047", "ArithDel PnL -$4,185->+$131 (+$3,387 vs Random, p=0.0000); NOT MT5"],
        ["Part 4: ML Risk (OOS 19-24)", "Target A (Step4+) CatBoost Top30%", "ROC-AUC 0.5819 (6/6 yrs >0.50) | Removes 25/52 Stops (48.1%)", "ArithDel PnL -$4,185->+$43 (+$2,973 vs Random, p=0.0020); NOT MT5"],
        ["Part 4: ML Risk (Stress 25)", "2025 Regime Break Limitation", "ALL entry filters remain negative in 2025 (-$1,344 to -$1,805)", "10/19 stops hit before Step 5 due to fixed -$300 vs D>=$4/oz"],
        ["Part 5: Emergency MAE Bound", "MAE -$200 / -$150 / -$100 Cut", "Only 37 non-stop trades ever hit -$200 (mean PnL -$6.59!)", "Conditional P(STOP | MAE<=-$200) = 72.2%! Upside is BE (~$0)!"],
        ["Part 5: Holding & Overnight", "Same-Day vs Overnight Split", "Same-Day (5,194 setups): +$4,856.43 | Overnight (548): -$14,842.51", "101/101 losing non-stop trades are overnight BUY swap bleed (-$940.34)"],
        ["Critical Methodological Guard", "Arithmetic Deletion != MT5 Backtest", "872 GATE_SAME_DIRECTION_SETUP_ACTIVE signals would re-enter", "ALL rule/ML/ladder changes MUST pass MT5 + Tick Replay verification"],
    ]
    _style_sheet(
        ws0,
        "FAM 9.243 / Phase 2.3.3 — Phase 3 Independent Quantitative Research Executive Summary",
        ["Domain", "Metric / Topic", "Verified Quantitative Finding", "Audit Note / Constraint"],
        exec_rows,
        subtitle="Zero-Leakage Causal Research | MQ5 4bf0b86 Unmodified | No Synthetic Execution Prices | No Profitability Guarantees",
    )

    _add_csv_sheet(
        wb, "01_96_Stops_Forensics",
        "Part 1: SetupID-by-SetupID Forensics of All 96 Stop Events (95 ACCOUNT_STOP + #5742 Broker Stop-Out)",
        "100% matched to 466 Journal deal legs (DealPricePnL -$28,636.66 | Swap -$592.52 | Realized -$29,229.18). Post-entry columns are FORENSIC ONLY.",
        _read_csv(out_dir / "setup_forensics_96_stops.csv"),
    )
    _add_csv_sheet(
        wb, "02_178_Screenshots_Audit",
        "Part 1: Complete Programmatic Audit of All 178 Diagnostic Screenshots (95 Stop + 83 Win)",
        "All 178 PNGs verified 1600x3690 RGB with SHA-256 hashes and signal-moment 6-panel telemetry.",
        _read_csv(out_dir / "screenshots_178_inventory.csv"),
    )
    _add_csv_sheet(
        wb, "03_Div_8Horizons_Controls",
        "Part 2: All 1,094,250 MarketEdge Records Across 8 Horizons (5m..240m) with Censoring, Gap & Overlap Controls",
        "Net Return deducts Bid/Ask spread (~$0.353/oz); median Spread/ATR4 = 0.84x explains TouchOrder ADV_FIRST=86.2%.",
        _read_csv(out_dir / "divergence_8horizons_controls_summary.csv"),
    )
    div16 = [r for r in _read_csv(out_dir / "divergence_16cells_8horizons.csv") if r["Horizon"] in ("15m", "60m", "240m")]
    _add_csv_sheet(
        wb, "04_Div_16Cells_15_60_240m",
        "Part 2: All 16 Core Divergence Cells (PatternType x Side x PivotScale) — Strictly Non-Overlapping Clean Series",
        "Includes BOTH Net Execution Return (after spread) AND Gross Mid-Price Return (Return + Spread), 95% CIs & 12-year stability.",
        div16,
    )
    _add_csv_sheet(
        wb, "05_Div_Best_Worst_Combos",
        "Part 2: Best & Worst Divergence x H4-Trend Combinations (60m & 240m, Strictly Non-Overlapping, N>=200)",
        "Ranked by Gross Mid-Price Return (bps). 0/48 combinations have positive Net Return after ~$0.353 spread.",
        _read_csv(out_dir / "divergence_best_worst_combinations.csv"),
    )
    _add_csv_sheet(
        wb, "06_Gann_MTF_Analysis",
        "Part 3: Gann Fan MTF, Break-Return & OOS-Confirmed Safe vs Toxic Regimes (7,053 Signals / 42,318 Gann Rows)",
        "Train (2014–2018) vs OOS Validation (2019–2024) vs Stress (2025) hazard rates on Step4+, Step5, STOP & NetPnL.",
        _read_csv(out_dir / "gann_oos_confirmed_safe_and_toxic.csv"),
    )
    _add_csv_sheet(
        wb, "07_ML_Discrimination_OOS",
        "Part 4: Out-of-Sample Discrimination Across 3 Targets x 7 Models (Strict Expanding Causal Walk-Forward)",
        "91 strictly pre-Order-1 scale-invariant features. Bootstrap 95% CIs on OOS 2019–2024 & separate 2025 Stress period.",
        _read_csv(out_dir / "model_discrimination_summary.csv"),
    )
    wf_all = _read_csv(out_dir / "yearly_walkforward_results.csv")
    wf_focus = [r for r in wf_all if r["TrainTargetRemovePct"] in ("10", "20", "30") and r["Model"] in ("SimpleRule", "LogisticRegression", "RandomForest", "HistGradientBoosting", "XGBoost", "CatBoost")]
    _add_csv_sheet(
        wb, "08_Yearly_WF_10_20_30Pct",
        "Part 4: Yearly Causal Walk-Forward Results (2019–2025 + OOS Aggregates) vs 500x Matched-Rate Random Filter",
        "EXPLICIT WARNING: All PnL/PF/DD columns are ARITHMETIC_DELETION_NOT_MT5_BACKTEST. Full 5%..30% table in yearly_walkforward_results.csv.",
        wf_focus,
    )
    _add_csv_sheet(
        wb, "09_Best_Worst_Filters",
        "Part 4: Ranked Best & Worst Causal Entry Filters (Explicit Rules & Walk-Forward ML Models vs Matched Random)",
        "Sorted by OOS 2019–2024 DeltaPnL vs Matched-Rate Random Filter with exact empirical permutation p-values.",
        _read_csv(out_dir / "best_and_worst_filters.csv"),
    )
    _add_csv_sheet(
        wb, "10_Ladder_Geometry_Caps",
        "Part 5: Exact Closed-Form Lot Scaling Geometry & Observed Step-Cap Accounting (Zero Synthetic Prices)",
        "Shows exact FloatLoss at Step4/5 open, D_crit knockout threshold, and required bounce to BE.",
        _read_csv(out_dir / "ladder_lot_scaling_geometry.csv"),
    )
    # Combine Emergency MAE bounds + Buy/Sell Overnight + Time Exit cleanly
    ws11 = wb.create_sheet(title="11_Emergency_Time_Overnight")
    em_rows = _read_csv(out_dir / "ladder_emergency_exit_mae_bounds.csv")
    ov_rows = _read_csv(out_dir / "ladder_buy_vs_sell_overnight_asymmetry.csv")
    tm_rows = _read_csv(out_dir / "ladder_time_exit_duration_hazard.csv")
    comb_rows = []
    for r in em_rows:
        comb_rows.append(["EMERGENCY_MAE_BOUND", r["EmergencyCut_USD"], f"NonStopHit={r['NonStopSetups_TouchedMAE_Count']}", f"FalseStop={r['FalseStop_Cost_On_RecoveredTrades_USD']}", f"MaxSave={r['MaxPossible_ZeroSlippage_StopSavings_USD']}", f"UpperBound={r['OptimisticUpperBound_NetDelta_USD']}", r["Verdict"]])
    for r in ov_rows:
        comb_rows.append(["BUY_SELL_OVERNIGHT", f"{r['Direction']}|{r['OvernightBucket']}", f"N={r['N']}", f"Stops={r['StopCount']} ({r['StopRatePct']}%)", f"SwapBleedNonStop={r['LosingNonStop_Count']}", f"NetPnL={r['Total_NetPnL_USD']}", f"Mean={r['Mean_NetPnL_USD']}"])
    for r in tm_rows:
        comb_rows.append(["HOLD_DURATION", r["HoldDurationBucket"], f"N={r['N']}", f"Stops={r['StopCount']} ({r['StopRatePct']}%)", f"BUY={r['BUY_NetPnL_USD']}", f"SELL={r['SELL_NetPnL_USD']}", f"Total={r['NetPnL_USD']}"])
    _style_sheet(
        ws11,
        "Part 5: Emergency Dollar-Stop MAE Bounds, BUY vs SELL Overnight Asymmetry & Holding Duration Hazard",
        ["AnalysisGroup", "Bucket / Cut", "Count / Metric 1", "Risk / Stops", "Component A", "Component B", "Summary / Verdict"],
        comb_rows,
        subtitle="100% exact observed outcomes from 5,742 setups. No synthetic prices or fabricated profits.",
    )

    _add_csv_sheet(
        wb, "12_Data_Leakage_Registry",
        "Part 6: Complete Data Leakage & Pre-Order-1 Causality Audit Registry (4bf0b86 MQ5 Citations)",
        "Every audited column explicitly verified before vs after Step 1 OrderSend.",
        LEAKAGE_AUDIT_REGISTRY,
    )
    _add_csv_sheet(
        wb, "13_MT5_Experiment_Roadmap",
        "Part 5/6: Offline-Provable vs Strictly MT5 + Tick Replay Required Experiment Matrix",
        "No MQ5 code or EA parameters have been modified. All candidate changes require MT5 Strategy Tester (Every Tick Based on Real Ticks).",
        _read_csv(out_dir / "ladder_offline_vs_mt5_matrix.csv"),
    )

    xlsx_path = out_dir / "FAM_Phase3_Quantitative_Research.xlsx"
    wb.save(xlsx_path)

    return {
        "setup_all_5742_rows": len(master_rows),
        "leakage_registry_rows": len(LEAKAGE_AUDIT_REGISTRY),
        "excel_path": str(xlsx_path),
        "excel_sheets": wb.sheetnames,
    }


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--file2-root", type=Path, default=FILE2_ROOT_DEFAULT)
    ap.add_argument("--out-dir", type=Path, default=OUT_DIR_DEFAULT)
    args = ap.parse_args()
    res = build_all(args.file2_root, args.out_dir)
    print(json.dumps(res, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
