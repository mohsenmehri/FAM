"""Strict regression & integrity tests for the independent audit of main@316d0ac:File2 + 4bf0b86."""
from __future__ import annotations

import csv
import hashlib
import json
from decimal import Decimal
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "reports" / "independent_audit_316d0ac"

EXPECTED_MQ5_SHA256 = "404395df322edca8c21ad70188f13cb0bec0f306181acc1ff140bdc94b374692"


def _read_csv(name: str):
    with open(OUT / name, "r", encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def _read_json(name: str):
    return json.loads((OUT / name).read_text(encoding="utf-8"))


def test_mq5_source_untouched_bit_identical_to_4bf0b86():
    mq5 = ROOT / "deliverables" / "FAM_v9_243_phase_2_3_3_exact_pattern_integrity.mq5"
    assert hashlib.sha256(mq5.read_bytes()).hexdigest() == EXPECTED_MQ5_SHA256


def test_task1_96_events_466_legs_and_cost_invariants():
    events = _read_csv("task1_96_stop_events.csv")
    legs = _read_csv("task1_466_stop_legs.csv")
    margins = _read_csv("task1_margin_events.csv")
    summary = _read_json("task1_summary.json")

    assert len(events) == 96
    assert sum(1 for r in events if r["EventType"] == "EA_ACCOUNT_STOP") == 95
    assert sum(1 for r in events if r["EventType"] == "STOP_OUT_MARGIN_CALL") == 1
    assert len(legs) == 466

    deal_sum = sum(Decimal(r["DealPricePnL_USD"]) for r in events)
    real_sum = sum(Decimal(r["RealizedPnL_USD"]) for r in events)
    res_sum = sum(Decimal(r["NonPriceResidual_SwapUSD"]) for r in events)
    assert deal_sum == Decimal("-28636.66")
    assert real_sum == Decimal("-29229.18")
    assert res_sum == Decimal("-592.52")
    assert real_sum - deal_sum == res_sum
    assert sum(Decimal(r["DealPricePnL_USD"]) for r in legs) == deal_sum

    # Zero-exception same-day vs overnight rule
    for r in events:
        ov = int(r["OvernightLegCount"])
        res = Decimal(r["NonPriceResidual_SwapUSD"])
        if ov == 0:
            assert res == Decimal("0.00"), f"Same-day event #{r['SetupID']} had residual {res}"
        elif r["Direction"] == "BUY":
            assert res < 0, f"Overnight BUY event #{r['SetupID']} had non-negative residual {res}"
        else:
            assert res > 0, f"Overnight SELL event #{r['SetupID']} had non-positive residual {res}"

    # Margin proof: 74 NOT_ENOUGH_MONEY + 1 STOP_OUT_MARGIN_CALL, all commission=0.00 and rate=0.002000
    nm = [m for m in margins if m["event_type"] == "NOT_ENOUGH_MONEY"]
    assert len(nm) == 74
    assert all(Decimal(m["commission"]) == Decimal("0.00") for m in nm)
    assert all(m["implied_margin_rate"] == "0.002000" for m in nm)
    assert summary["stop_out_margin_level_pct"] == "17.19"
    assert summary["final_balance_usd"] == "13.92"

    # Algebraic proof check for #5735 (Step 3) and #5506 (Step 4 margin rejection)
    ev_by_id = {int(r["SetupID"]): r for r in events}
    assert int(ev_by_id[5735]["MaxStep"]) == 3
    assert Decimal(ev_by_id[5735]["ATRDistance_USD"]) >= Decimal("12.00")
    assert int(ev_by_id[5506]["MaxStep"]) == 4
    assert int(ev_by_id[5506]["MarginRejectionsDuringSetup"]) == 1


def test_task2_counterfactual_replayability_and_101_losing_nonstop():
    steps = _read_csv("task2_step_pnl_breakdown.csv")
    lns = _read_csv("task2_losing_nonstop_101_deals.csv")
    s = _read_json("task2_audit_summary.json")

    assert sum(int(r["TotalSetups"]) for r in steps) == 5742
    assert sum(int(r["StopCount"]) for r in steps) == 95
    assert sum(Decimal(r["ClosedNetPnL_USD"]) for r in steps) == Decimal("-9743.51")
    assert sum(Decimal(r["TotalIncludingStopOut_USD"]) for r in steps) == Decimal("-9986.08")

    assert len(lns) == 101
    assert all(r["Direction"] == "BUY" for r in lns)
    assert sum(int(r["LegCount"]) for r in lns) == 381
    assert sum(Decimal(r["DealPricePnL_USD"]) for r in lns) == Decimal("154.67")
    assert sum(Decimal(r["RealizedPnL_USD"]) for r in lns) == Decimal("-940.34")
    assert sum(Decimal(r["NonPriceCost_SwapUSD"]) for r in lns) == Decimal("-1095.01")
    assert s["losing_nonstop_101_audit"]["required_extra_move_usd_per_oz"]["max_setup_id"] == 1352

    assert s["concurrency_gate_ds10_census"]["ACCEPTED"] == 5742
    assert s["concurrency_gate_ds10_census"]["GATE_SAME_DIRECTION_SETUP_ACTIVE"] == 872
    assert s["ds05c_discrete_events_only"]["total_rows"] == 27196
    assert s["ds05c_discrete_events_only"]["contains_ohlc_or_tick_stream"] is False

    # Every counterfactual verdict explicitly rejects pure offline full replayability
    vm = s["replayability_verdict_matrix"]
    assert vm["cap_steps_at_3_or_4_without_hard_stop"]["offline_replayable"] is False
    assert vm["change_step_spacing_and_lot_sizes"]["offline_replayable"] is False
    assert vm["enable_real_cost_breakeven_inp_reference_be_use_real_costs"]["offline_replayable"] is False


def test_task3_zero_leakage_risk_scores_and_yearly_reconciliation():
    scores = _read_csv("task3_setup_risk_scores.csv")
    yearly = _read_csv("task3_yearly_oos_impact.csv")
    s = _read_json("task3_model_summary.json")

    assert len(scores) == 5742
    sids = [int(r["SetupID"]) for r in scores]
    assert sids == list(range(1, 5743))

    # Strict zero-leakage check: 2014-2018 rows are TRAIN_ONLY with blank OOS scores
    train_only = [r for r in scores if r["SplitRole"] == "TRAIN_ONLY"]
    oos_complete = [r for r in scores if r["SplitRole"] == "OOS_COMPLETE"]
    oos_2025 = [r for r in scores if r["SplitRole"] == "OOS_2025_INCOMPLETE"]
    assert len(train_only) == 1932
    assert len(oos_complete) == 3272
    assert len(oos_2025) == 538
    assert all(r["RiskScore_Composite"] == "" and r["Flag_Top20_Composite"] == "" for r in train_only)

    # Exact boundary exclusions verified
    be = s["boundary_exclusions_by_test_year"]
    assert be["2019"] == []
    assert be["2020"] == [2390]
    assert be["2021"] == [2874]
    assert be["2022"] == [3406]
    assert be["2023"] == []
    assert be["2024"] == [4588]
    assert be["2025"] == []

    # Feature list contains zero forbidden post-fill / forming / dollar-level features
    forbidden = {
        "FillPrice", "CounterEMA200", "EMA200EntryBeyondAtEntry", "EMA200TPBeyondAtEntry",
        "RoomAgainstATR_H1", "RoomWithATR_H1", "RoomAgainstATR_H4", "RoomWithATR_H4",
        "atr_distance_usd", "Balance", "Equity", "FinalProfit", "CloseTime",
    }
    assert len(s["primary_features"]) == 74
    assert forbidden.isdisjoint(set(s["primary_features"]))

    # Reconcile CSV flags directly against task3_yearly_oos_impact.csv for Composite 2019..2025
    by_yr = {}
    for r in oos_complete + oos_2025:
        sc = float(r["RiskScore_Composite"])
        thr = float(r["TrainThreshold_Composite_Q80"])
        fl = int(r["Flag_Top20_Composite"])
        assert fl == (1 if sc >= thr else 0)
        by_yr.setdefault(int(r["EntryYear"]), []).append(r)

    comp_rows = {r["Period"]: r for r in yearly if r["Model"] == "Composite"}
    for yr in range(2019, 2026):
        key = "2025_INCOMPLETE" if yr == 2025 else str(yr)
        row = comp_rows[key]
        grp = by_yr[yr]
        flagged = [x for x in grp if x["Flag_Top20_Composite"] == "1"]
        assert int(row["TotalSetups"]) == len(grp)
        assert int(row["RemovedCount"]) == len(flagged)
        assert int(row["StopsAvoided"]) == sum(1 for x in flagged if x["FinalEvent"] == "STOP")
        assert int(row["StopsTotal"]) == sum(1 for x in grp if x["FinalEvent"] == "STOP")
        lp = sum(Decimal(x["FinalProfit_Labels_USD"]) for x in flagged if Decimal(x["FinalProfit_Labels_USD"]) > 0)
        al = sum(-Decimal(x["FinalProfit_Labels_USD"]) for x in flagged if Decimal(x["FinalProfit_Labels_USD"]) < 0)
        assert Decimal(row["LostProfit_USD"]) == lp
        assert Decimal(row["AvoidedLoss_USD"]) == al
        assert Decimal(row["NetPnLImpact_USD"]) == al - lp

    # Incomplete 2025 is strictly excluded from 2019-2024_COMPLETE total
    agg = comp_rows["2019-2024_COMPLETE"]
    assert int(agg["TotalSetups"]) == 3272
    assert Decimal(agg["NetPnLImpact_USD"]) == Decimal("2105.96")
    assert Decimal(comp_rows["2025_INCOMPLETE"]["NetPnLImpact_USD"]) == Decimal("147.75")
