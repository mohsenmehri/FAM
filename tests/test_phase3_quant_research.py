"""Regression & invariant tests for Phase 3 Independent Quantitative Research deliverables."""
from __future__ import annotations

import csv
import json
import sys
from decimal import Decimal
from pathlib import Path

import openpyxl

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts.phase3_quant_research.common import (
    EXPECTED_MQ5_SHA256_4BF0B86,
    LEAKAGE_AUDIT_REGISTRY,
    OUT_DIR_DEFAULT,
    verify_mq5_untouched,
)


def _read_csv(name: str):
    with open(OUT_DIR_DEFAULT / name, "r", encoding="utf-8-sig", newline="") as fh:
        return list(csv.DictReader(fh))


def test_mq5_4bf0b86_untouched():
    sha = verify_mq5_untouched()
    assert sha == EXPECTED_MQ5_SHA256_4BF0B86


def test_all_required_deliverables_exist():
    required = [
        "PHASE3_QUANTITATIVE_RESEARCH_REPORT_FA.md",
        "DATA_LEAKAGE_AUDIT_FA.md",
        "LIMITATIONS_AND_MT5_EXPERIMENTS_FA.md",
        "FAM_Phase3_Quantitative_Research.xlsx",
        "setup_all_5742_results.csv",
        "setup_model_scores_5742.csv",
        "yearly_walkforward_results.csv",
        "best_and_worst_filters.csv",
        "model_discrimination_summary.csv",
        "data_leakage_audit_registry.csv",
        "setup_forensics_96_stops.csv",
        "stop_96_vs_480_matched_winners.csv",
        "screenshots_178_inventory.csv",
        "divergence_8horizons_controls_summary.csv",
        "divergence_16cells_8horizons.csv",
        "divergence_geometry_and_trend_bins.csv",
        "divergence_best_worst_combinations.csv",
        "gann_42318_full_analysis.csv",
        "gann_oos_confirmed_safe_and_toxic.csv",
        "ladder_step_caps_analysis.csv",
        "ladder_atr_spacing_regime_by_year.csv",
        "ladder_lot_scaling_geometry.csv",
        "ladder_trend_pause_causal_hazard.csv",
        "ladder_time_exit_duration_hazard.csv",
        "ladder_emergency_exit_mae_bounds.csv",
        "ladder_buy_vs_sell_overnight_asymmetry.csv",
        "ladder_offline_vs_mt5_matrix.csv",
    ]
    for fn in required:
        p = OUT_DIR_DEFAULT / fn
        assert p.exists(), f"Missing required deliverable: {p}"
        assert p.stat().st_size > 200, f"Deliverable unexpectedly small: {p}"


def test_master_5742_exact_accounting_invariants():
    rows = _read_csv("setup_all_5742_results.csv")
    assert len(rows) == 5742
    assert sum(int(r["TargetC_Stop"]) for r in rows) == 96
    assert sum(int(r["TargetA_Step4Plus"]) for r in rows) == 664
    assert sum(int(r["TargetB_Step5"]) for r in rows) == 261
    total_pnl = sum(Decimal(r["FinalProfit_USD"]) for r in rows)
    assert total_pnl == Decimal("-9986.08")
    r5742 = next(r for r in rows if int(r["SetupID"]) == 5742)
    assert r5742["CloseReason"] == "BROKER_STOP_OUT"
    assert Decimal(r5742["FinalProfit_USD"]) == Decimal("-242.57")


def test_part1_stop_forensics_and_178_screenshots():
    p1 = json.loads((OUT_DIR_DEFAULT / "part1_stop_forensics_summary.json").read_text(encoding="utf-8"))
    assert p1["events_analyzed"] == 96
    assert p1["matched_control_pairs"] == 480
    assert p1["deal_price_pnl_usd"] == "-28636.66"
    assert p1["realized_pnl_usd"] == "-29229.18"
    assert p1["non_price_swap_usd"] == "-592.52"
    assert p1["screenshots_178_audit"]["total_screenshots_verified"] == 178
    assert p1["screenshots_178_audit"]["stop_screenshots_count"] == 95
    assert p1["screenshots_178_audit"]["win_screenshots_count"] == 83
    assert p1["screenshots_178_audit"]["all_dimensions_1600x3690"] is True


def test_part2_and_part3_full_dataset_census():
    p2 = json.loads((OUT_DIR_DEFAULT / "part2_divergence_summary.json").read_text(encoding="utf-8"))
    assert p2["divergence_candidates_total"] == 1091196
    assert p2["market_edge_total_rows"] == 1094250
    assert len(p2["horizons_8_summary"]) == 8

    p3 = json.loads((OUT_DIR_DEFAULT / "part3_gann_summary.json").read_text(encoding="utf-8"))
    assert p3["total_trading_signals"] == 7053
    assert p3["total_gann_records"] == 42318
    assert p3["executed_setups"] == 5742


def test_part4_zero_leakage_and_causal_walkforward_guards():
    p4 = json.loads((OUT_DIR_DEFAULT / "part4_risk_prediction_summary.json").read_text(encoding="utf-8"))
    assert p4["n_setups"] == 5742
    assert p4["n_scale_invariant_features"] == 91
    assert "atr_distance_usd" not in p4["feature_names"]
    forbidden = {
        x["ColumnOrGroup"].lower()
        for x in LEAKAGE_AUDIT_REGISTRY
        if x["StatusInPhase3Models"].startswith("EXCLUDED")
    }
    for fn in p4["feature_names"]:
        assert fn.lower() not in forbidden

    # Verify per-SetupID model scores strictly withhold OOS scores for 2014-2018 train period
    sc_rows = _read_csv("setup_model_scores_5742.csv")
    assert len(sc_rows) == 5742
    for r in sc_rows:
        yr = int(r["EntryYear"])
        if yr <= 2018:
            assert r["WF_Split"] == "INITIAL_TRAIN_2014_2018_NO_OOS_SCORE"
            assert r["Score_B_Step5_HistGradientBoosting"] == ""
        elif yr <= 2024:
            assert r["WF_Split"] == "OOS_WALKFORWARD_VAL_2019_2024"
            assert r["Score_B_Step5_HistGradientBoosting"] != ""
        else:
            assert r["WF_Split"] == "OOS_STRESS_2025"
            assert r["Score_B_Step5_HistGradientBoosting"] != ""

    # Verify strict separation label on ALL arithmetic-deletion results
    wf_rows = _read_csv("yearly_walkforward_results.csv")
    assert len(wf_rows) == 3 * 7 * 9 * 6  # 3 targets x 7 models x (7 yrs + 2 aggs) x 6 thresholds
    assert all(r["EvaluationType"] == "ARITHMETIC_DELETION_NOT_MT5_BACKTEST" for r in wf_rows)

    bf_rows = _read_csv("best_and_worst_filters.csv")
    assert len(bf_rows) >= 20
    assert all(r["EvaluationType"] == "ARITHMETIC_DELETION_NOT_MT5_BACKTEST" for r in bf_rows)


def test_excel_workbook_14_sheets_valid():
    wb = openpyxl.load_workbook(OUT_DIR_DEFAULT / "FAM_Phase3_Quantitative_Research.xlsx", read_only=True)
    assert len(wb.sheetnames) == 14
    assert wb.sheetnames[0] == "00_Executive_Summary"
    assert wb.sheetnames[-1] == "13_MT5_Experiment_Roadmap"
    for name in wb.sheetnames:
        ws = wb[name]
        assert ws.max_row >= 5, f"Sheet {name} has too few rows: {ws.max_row}"
    wb.close()
