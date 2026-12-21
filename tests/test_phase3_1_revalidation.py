"""Comprehensive verification suite for Phase 3.1 Independent Revalidation (Items 1-15)."""
import csv
import hashlib
import json
import subprocess
from pathlib import Path

import openpyxl
import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]
OUT_DIR = REPO_ROOT / "reports" / "phase3_1_revalidation"
MQ5_PATH = REPO_ROOT / "deliverables" / "FAM_v9_243_phase_2_3_3_exact_pattern_integrity.mq5"
EXPECTED_MQ5_SHA = "404395df322edca8c21ad70188f13cb0bec0f306181acc1ff140bdc94b374692"


def _read_csv(name: str):
    with open(OUT_DIR / name, "r", encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def _read_json(name: str):
    return json.loads((OUT_DIR / name).read_text(encoding="utf-8"))


def test_mq5_and_prior_reports_untouched():
    sha = hashlib.sha256(MQ5_PATH.read_bytes()).hexdigest()
    assert sha == EXPECTED_MQ5_SHA
    res = subprocess.run(
        ["git", "status", "--porcelain"],
        cwd=REPO_ROOT, capture_output=True, text=True, check=True
    )
    for line in res.stdout.splitlines():
        path = line[3:].strip()
        assert not path.startswith("deliverables/"), f"Deliverable modified: {path}"
        assert not path.startswith("reports/phase3_quant_research/"), f"Prior Phase 3 report modified: {path}"
        assert not path.startswith("reports/forensic_audit/"), f"Prior forensic report modified: {path}"
        assert not path.startswith("scripts/phase3_quant_research/"), f"Prior Phase 3 script modified: {path}"


def test_p0_1_setup_5742_exact_correction():
    s0 = _read_json("p0_forensic_summary.json")["p0_1_setup_5742"]
    assert s0["close_time_verified"] == "2025.10.27 11:36:00"
    assert s0["hold_min_verified"] == pytest.approx(207.0, abs=1e-6)
    assert s0["realized_pnl_verified"] == pytest.approx(-242.57, abs=1e-6)
    assert s0["same_day_count"] == 5195
    assert s0["overnight_count"] == 547
    assert s0["same_day_count"] + s0["overnight_count"] == 5742
    assert s0["same_day_net_pnl"] == pytest.approx(4613.86, abs=0.01)
    assert s0["overnight_net_pnl"] == pytest.approx(-14599.94, abs=0.01)
    assert s0["same_day_net_pnl"] + s0["overnight_net_pnl"] == pytest.approx(-9986.08, abs=0.01)
    assert s0["under_4h_net_pnl"] == pytest.approx(13060.46, abs=0.01)


def test_p0_2_ontick_mae_order_and_4097():
    m2 = _read_json("p0_forensic_summary.json")["p0_2_mae_and_4097"]
    cp = m2["mq5_code_proof"]
    assert cp["AccountStopCheck_call_line"] == 53373
    assert cp["ManageSetups_call_line"] == 53377
    assert cp["AccountStopCheck_call_line"] < cp["ManageSetups_call_line"]
    assert cp["CloseSetupWithReason_calls_UpdateDrawdown"] is False
    assert m2["account_stops_total"] == 95
    assert m2["account_stops_mae_lt_300"] == 95
    assert m2["account_stops_mae_max"] == pytest.approx(299.99, abs=0.01)

    rows = _read_csv("p0_mae_gap_root_cause_96_stops.csv")
    assert len(rows) == 96
    r4097 = next(r for r in rows if r["SetupID"] == "4097")
    assert r4097["Direction"] == "BUY"
    assert float(r4097["RX_MAEMoney_USD"]) == pytest.approx(125.41, abs=0.01)
    assert float(r4097["FinalProfit_USD"]) == pytest.approx(-307.06, abs=0.01)
    assert float(r4097["Gap_AbsFinalPnL_Minus_MAE_USD"]) == pytest.approx(181.65, abs=0.01)


def test_p0_3_emergency_stop_assumptions_not_upper_bound():
    ov = _read_json("p0_forensic_summary.json")["p0_3_emergency_stop_overshoot"]
    assert ov["naive_mae_upper_bound_claim_verdict"] == "REFUTED_NOT_AN_EXACT_UPPER_BOUND"
    assert ov["observed_300_stop_overshoot_median_usd"] == pytest.approx(0.70, abs=0.01)
    assert ov["observed_300_stop_overshoot_mean_usd"] == pytest.approx(5.12, abs=0.01)
    assert ov["observed_300_stop_overshoot_p90_usd"] == pytest.approx(8.75, abs=0.01)
    assert ov["observed_300_stop_overshoot_max_usd"] == pytest.approx(118.67, abs=0.01)

    rows = _read_csv("p0_emergency_stop_assumptions_audit.csv")
    assert len(rows) == 25
    naive_300 = next(r for r in rows if r["Cap_USD"] == "300" and r["SensitivityRegime"].startswith("1_NAIVE"))
    naive_250 = next(r for r in rows if r["Cap_USD"] == "250" and r["SensitivityRegime"].startswith("1_NAIVE"))
    assert int(naive_300["MissedStopsInNaiveMAE"]) == 95
    assert int(naive_250["MissedStopsInNaiveMAE"]) == 3


def test_p0_4_nonprice_residual_and_unknown_split():
    np4 = _read_json("p0_forensic_summary.json")["p0_4_swap_commission_residual"]
    assert np4["matched_setups"] == 5742
    assert np4["matched_legs"] == 11644
    assert np4["all_matched_deal_price_pnl"] == pytest.approx(-8137.52, abs=0.01)
    assert np4["all_matched_realized_pnl"] == pytest.approx(-9986.08, abs=0.01)
    assert np4["all_matched_combined_residual"] == pytest.approx(-1848.56, abs=0.01)
    assert np4["direct_per_deal_swap"] == "UNKNOWN"
    assert np4["direct_per_deal_commission"] == "UNKNOWN"
    assert np4["direct_per_deal_fee"] == "UNKNOWN"

    rows = {r["Cohort"]: r for r in _read_csv("p0_nonprice_residual_by_cohort.csv")}
    assert int(rows["SAME_DAY_BUY"]["MatchedSetups"]) + int(rows["SAME_DAY_SELL"]["MatchedSetups"]) == 5195
    assert int(rows["SAME_DAY_BUY"]["SetupsWithNonZeroResidual"]) == 0
    assert int(rows["SAME_DAY_SELL"]["SetupsWithNonZeroResidual"]) == 0
    assert float(rows["SAME_DAY_BUY"]["CombinedNonPriceResidual_Observed_USD"]) == pytest.approx(0.0, abs=1e-6)
    assert float(rows["SAME_DAY_SELL"]["CombinedNonPriceResidual_Observed_USD"]) == pytest.approx(0.0, abs=1e-6)
    assert float(rows["OVERNIGHT_BUY"]["CombinedNonPriceResidual_Observed_USD"]) == pytest.approx(-1982.13, abs=0.01)
    assert float(rows["OVERNIGHT_SELL"]["CombinedNonPriceResidual_Observed_USD"]) == pytest.approx(133.57, abs=0.01)
    assert int(rows["NONSTOP_LOSERS"]["MatchedSetups"]) == 101
    assert float(rows["NONSTOP_LOSERS"]["CombinedNonPriceResidual_Observed_USD"]) == pytest.approx(-1095.01, abs=0.01)
    for r in rows.values():
        assert r["DirectPerDealSwap_USD"] == "UNKNOWN"
        assert r["DirectPerDealCommission_USD"] == "UNKNOWN"
        assert r["DirectPerDealFee_USD"] == "UNKNOWN"


def test_p1_6_exact_four_reviewer_figures():
    rows = {r["Case"]: r for r in _read_csv("p1_reviewer_4figures_reproduction.csv")}
    assert len(rows) == 4
    expected = {
        "1_Original_HistGB_91_SKF": 130.76,
        "2_Forward_Calibration_91_NestedYearly2016": -55.78,
        "3_Without_SpreadToLadderD_90_SKF": -1062.68,
        "4_Forward_Without_Spread_90_NestedYearly2016": -841.31,
    }
    for case, target in expected.items():
        r = rows[case]
        assert r["SklearnVersion"] == "1.8.0"
        assert float(r["Reproduced_NetPnL"]) == pytest.approx(target, abs=0.005)
        assert abs(float(r["ExactDiff_USD"])) < 0.005


def test_p1_7_91_feature_origin_audit():
    rows = _read_csv("p1_feature_origin_audit_91.csv")
    assert len(rows) == 91
    t1 = [r for r in rows if r["ProductionCandidateEligibility"] == "YES_TIER1_STRICT_PRE_ORDERSEND"]
    t2 = [r for r in rows if r["ProductionCandidateEligibility"].startswith("TIER2_")]
    ex = [r for r in rows if r["ProductionCandidateEligibility"].startswith("NO_EXCLUDED")]
    assert len(t1) == 25
    assert len(t2) == 65
    assert len(ex) == 1
    assert ex[0]["FeatureName"] == "spread_to_ladder_d"


def test_p1_8_and_9_multiple_testing_zero_survive():
    orig = _read_csv("p1_phase3_original_126_multiple_testing.csv")
    assert len(orig) == 126
    assert sum(1 for r in orig if r["Survives_BH_FDR_05_Net"] == "YES") == 0
    assert sum(1 for r in orig if r["Survives_Holm_05_Net"] == "YES") == 0
    assert min(float(r["Empirical_P_Net_k1_B501"]) for r in orig) == pytest.approx(1.0 / 501.0, abs=1e-5)
    assert min(float(r["BH_FDR_q_Net_126"]) for r in orig) == pytest.approx(0.071856, abs=1e-4)

    allreg = _read_csv("p1_model_comparison_all_regimes.csv")
    assert len(allreg) == 1008  # 2 tiers x 4 regimes x 126 combos
    assert sum(1 for r in allreg if r["OOS19_24_Survives_BH_FDR_05_Net"] == "YES") == 0
    # Matched removal rate has 0 profitable models in BOTH tiers
    matched = [r for r in allreg if r["ThresholdRegime"] == "Matched_RemovalRate"]
    assert len(matched) == 252
    assert sum(1 for r in matched if float(r["OOS19_24_NetPnL_USD"]) > 0.0) == 0


def test_p1_10_2025_stop_subtype_split():
    rows = {r["Cohort2025"]: r for r in _read_csv("p1_2025_baseline_stop_subtype_split.csv")}
    assert int(rows["2025_ALL_SETUPS"]["Count"]) == 538
    assert float(rows["2025_ALL_SETUPS"]["NetPnL_USD"]) == pytest.approx(-1804.85, abs=0.01)
    assert int(rows["2025_ACCOUNT_STOP_ONLY"]["Count"]) == 18
    assert float(rows["2025_ACCOUNT_STOP_ONLY"]["NetPnL_USD"]) == pytest.approx(-5445.79, abs=0.01)
    assert int(rows["2025_BROKER_STOP_OUT_5742_ONLY"]["Count"]) == 1
    assert float(rows["2025_BROKER_STOP_OUT_5742_ONLY"]["NetPnL_USD"]) == pytest.approx(-242.57, abs=0.01)
    assert int(rows["2025_NON_STOP_ONLY"]["Count"]) == 519
    assert float(rows["2025_NON_STOP_ONLY"]["NetPnL_USD"]) == pytest.approx(3883.51, abs=0.01)
    assert (
        float(rows["2025_ACCOUNT_STOP_ONLY"]["NetPnL_USD"])
        + float(rows["2025_BROKER_STOP_OUT_5742_ONLY"]["NetPnL_USD"])
        + float(rows["2025_NON_STOP_ONLY"]["NetPnL_USD"])
    ) == pytest.approx(-1804.85, abs=0.01)


def test_p2_11_and_12_ladder_geometry_and_7_d_regimes():
    geom = _read_csv("p2_ladder_geometry_5742.csv")
    assert len(geom) == 5742

    d7 = _read_csv("p2_d_regimes_7_summary.csv")
    assert len(d7) == 7
    assert sum(int(r["Count"]) for r in d7) == 5742
    assert sum(int(r["StopsTotal"]) for r in d7) == 96
    assert sum(float(r["NetPnL_USD"]) for r in d7) == pytest.approx(-9986.08, abs=0.02)
    # Left tail D < $1.00 trap
    r_left = next(r for r in d7 if r["D_Regime"] == "1_D_lt_1")
    assert int(r_left["Count"]) == 2542
    assert float(r_left["NetPnL_USD"]) == pytest.approx(-8636.14, abs=0.02)
    assert float(r_left["ProfitFactor"]) == pytest.approx(0.345, abs=0.002)


def test_p2_13_midflight_step3_1601_and_step4_664():
    s3 = _read_csv("p2_midflight_step3_1601_models.csv")
    s4 = _read_csv("p2_midflight_step4_664_models.csv")
    assert len(s3) == 60
    assert len(s4) == 60
    assert int(s3[0]["TotalSetupsAtStep"]) == 1601
    assert int(s4[0]["TotalSetupsAtStep"]) == 664
    assert sum(1 for r in s3 if r["OOS19_24_Survives_BH_FDR_05_Net"] == "YES") == 0
    assert sum(1 for r in s4 if r["OOS19_24_Survives_BH_FDR_05_Net"] == "YES") == 0
    # Verify Step 3 CatBoost Target_WillStop @30% Matched_Rate 2025 improvement & #5742 catch
    cb3 = next(
        r for r in s3
        if r["Target"] == "Target_WillStop"
        and r["Model"] == "CatBoost"
        and r["ThresholdRegime"] == "Matched_Rate"
        and r["TargetStopScalePct"] == "30"
    )
    assert float(cb3["Y2025_DeltaVsBase_USD"]) == pytest.approx(854.16, abs=0.02)
    assert int(cb3["Y2025_BrokerSO5742Caught"]) == 1


def test_p2_14_midflight_deltas_and_simpsons_paradox():
    rows = _read_csv("p2_midflight_feature_deltas_all_trades.csv")
    assert len(rows) == 164
    sig = [r for r in rows if r["Significant_BH_05"] == "YES"]
    assert len(sig) == 12
    conf = [r for r in sig if r["DirectionConfounded_SimpsonsParadox"] == "YES"]
    non_conf = [r for r in sig if r["DirectionConfounded_SimpsonsParadox"] == "NO"]
    assert len(conf) == 6
    assert len(non_conf) == 6
    # All significant Gann rows must be flagged as Simpson's Paradox direction-confounded
    gann_sig = [r for r in sig if "Gann" in r["Metric"]]
    assert len(gann_sig) == 5
    assert all(r["DirectionConfounded_SimpsonsParadox"] == "YES" for r in gann_sig)
    # Step5 H1_DI_Aligned_Level on STOPS_ONLY must be bidirectionally significant on BOTH BUY & SELL
    s5_di = next(
        r for r in non_conf
        if r["AtStep"] == "Step5"
        and r["Comparison"] == "STOPS_ONLY_vs_ALL_WINNERS"
        and r["Metric"] == "H1_DI_Aligned_Level"
    )
    assert float(s5_di["BUY_Only_P"]) < 0.05
    assert float(s5_di["SELL_Only_P"]) < 0.05


def test_p2_15_roadmap_and_deliverables_complete():
    rm = _read_csv("p2_prioritized_mt5_experiments.csv")
    assert len(rm) == 8
    assert rm[0]["ExperimentID"] == "EXP-01"
    assert rm[-1]["ExperimentID"] == "EXP-08_REJECTED"
    assert rm[-1]["Tier"] == "TIER4_DO_NOT_DEPLOY"

    wb_path = OUT_DIR / "FAM_Phase3_1_Revalidation_Workbook.xlsx"
    assert wb_path.exists() and wb_path.stat().st_size > 100_000
    wb = openpyxl.load_workbook(wb_path, read_only=True)
    assert len(wb.sheetnames) == 15
    for name in wb.sheetnames:
        ws = wb[name]
        assert ws.max_row >= 5, f"Sheet {name} appears empty"
    wb.close()

    tr_md = (OUT_DIR / "REVIEWER_15_POINTS_TRACEABILITY_FA.md").read_text(encoding="utf-8")
    rp_md = (OUT_DIR / "PHASE3_1_INDEPENDENT_REVALIDATION_REPORT_FA.md").read_text(encoding="utf-8")
    for needle in (EXPECTED_MQ5_SHA, "2025.10.27 11:36:00", "-8636.14", "0.071856", "UNKNOWN", "پارادوکس سیمپسون"):
        assert needle in rp_md, f"Missing '{needle}' in main report"
    assert "| **15** |" in tr_md
    assert "| **1** |" in tr_md
