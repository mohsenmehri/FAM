"""V2.1 Exact Per-Leg Real Cost Engine & V2-vs-V2.1 Discrepancy Analysis.

Fixes P0 findings from the independent V2 audit (commit 3eaf041):
1. Computes LotNights independently per position leg from each leg's actual OpenTime
   (DS-06 / DS-07 cross-verified) to CloseTime:
      True LotNights = SUM_i (lot_i * calendar_nights(OpenTime_i, CloseTime))
   - Total across 101 losing non-stop setups: 11.99 (vs V2's 16.81; 44/101 setups differed).
   - Regression case #4153: 0.04 lot-nights (Step 1: 0.01*4=0.04; Steps 2-5: 0 nights each)
     vs V2's erroneous 0.60 (0.15*4).
2. Eliminates premature 3-decimal rounding of Weighted Average Entry price.
   Computes GrossPricePnL directly as exact Decimal sum of individual leg price PnLs:
      LegGrossPricePnL_i = lot_i * 100 * (ClosePrice - FillPrice_i) * side_sign
   - Total across 101 losing non-stop setups: +$155.19 (exact integer cents on all 381 legs).
   - Reconciles root causes of 155.19 (exact) vs 155.31 (V2 Excel formula with 3-dec K)
     vs 155.21 (V2 README ad-hoc Python float/ROUND_HALF_EVEN snippet).
3. Keeps Swap, Commission, and other unproven cost components explicitly UNKNOWN.
"""
from __future__ import annotations

from collections import defaultdict
from datetime import datetime
from decimal import Decimal, ROUND_HALF_UP
from typing import Any

from v2_common import calendar_nights, cents_to_float, to_cents

STEP_LOT_DEC: dict[int, Decimal] = {
    1: Decimal("0.01"),
    2: Decimal("0.02"),
    3: Decimal("0.03"),
    4: Decimal("0.04"),
    5: Decimal("0.05"),
}


def _r2(d: Decimal) -> Decimal:
    return d.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def _r3(d: Decimal) -> Decimal:
    return d.quantize(Decimal("0.001"), rounding=ROUND_HALF_UP)


def _parse_dt(ts: str) -> datetime:
    return datetime.strptime(ts.strip(), "%Y.%m.%d %H:%M:%S")


def compute_setup_per_leg_costs(
    setup_id: int,
    side: str,
    final_event: str,
    target_type: str,
    max_step: int,
    step1_open_time: str,
    close_time: str,
    close_price_str: str,
    final_profit_str: str,
    legs: list[dict[str, str]],
) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    """Pure deterministic Decimal per-leg cost computation for one setup (also directly unit-testable)."""
    sign = Decimal("1") if side == "BUY" else Decimal("-1")
    exit_p = Decimal(close_price_str)
    realized_p = Decimal(final_profit_str)
    setup_nights = calendar_nights(step1_open_time, close_time)
    dur_hours = round((_parse_dt(close_time) - _parse_dt(step1_open_time)).total_seconds() / 3600.0, 4)

    ordered = sorted(legs, key=lambda x: int(x["StepNo"]))
    leg_records: list[dict[str, Any]] = []

    tot_lot = Decimal("0")
    w_entry_num = Decimal("0")
    true_lot_nights = Decimal("0")
    direct_gross_exact = Decimal("0")
    pos_realized_sum = Decimal("0")

    for l in ordered:
        step_no = int(l["StepNo"])
        lot = STEP_LOT_DEC[step_no]
        leg_open = l["OpenTime"]
        leg_nights = calendar_nights(leg_open, close_time)
        leg_ln = (lot * Decimal(leg_nights)).quantize(Decimal("0.01"))
        fill_p = Decimal(l["FillPrice"])
        leg_gross = lot * Decimal("100") * (exit_p - fill_p) * sign
        leg_gross_r2 = _r2(leg_gross)
        pos_real = Decimal(l["PositionRealizedProfit"])
        leg_implied = _r2(pos_real - leg_gross_r2)

        tot_lot += lot
        w_entry_num += lot * fill_p
        true_lot_nights += leg_ln
        direct_gross_exact += leg_gross
        pos_realized_sum += pos_real

        leg_records.append({
            "setup_id": setup_id,
            "position_id": int(l["PositionID"]),
            "step_no": step_no,
            "side": side,
            "final_event": final_event,
            "leg_open_time": leg_open,
            "close_time": close_time,
            "leg_calendar_nights": leg_nights,
            "leg_lot": float(lot),
            "leg_lot_dec": lot,
            "leg_lot_nights": float(leg_ln),
            "leg_lot_nights_dec": leg_ln,
            "leg_fill_price": float(fill_p),
            "leg_fill_price_dec": fill_p,
            "close_price": float(exit_p),
            "close_price_dec": exit_p,
            "leg_gross_pnl": float(leg_gross_r2),
            "leg_gross_pnl_dec": leg_gross,
            "pos_realized_pnl": float(pos_real),
            "pos_realized_pnl_dec": pos_real,
            "leg_implied_cost": float(leg_implied),
            "leg_implied_cost_dec": leg_implied,
            "swap": "UNKNOWN",
            "commission": "UNKNOWN",
        })

    v2_lot_nights = (tot_lot * Decimal(setup_nights)).quantize(Decimal("0.01"))
    exact_wavg = (w_entry_num / tot_lot) if tot_lot > 0 else Decimal("0")
    v2_rounded_k = _r3(exact_wavg)
    v2_excel_gross = _r2(tot_lot * Decimal("100") * _r3((exit_p - v2_rounded_k) * sign))
    v2_pyfloat_gross = Decimal(f"{round(float(tot_lot) * 100.0 * round((float(exit_p) - float(v2_rounded_k)) * float(sign), 3), 2):.2f}")

    direct_gross_r2 = _r2(direct_gross_exact)
    implied_cost = _r2(realized_p - direct_gross_r2)
    cost_per_true_ln = _r2(implied_cost / true_lot_nights) if true_lot_nights > 0 else None

    setup_rec = {
        "setup_id": setup_id,
        "side": side,
        "final_event": final_event,
        "target_type": target_type,
        "max_step": max_step,
        "open_time": step1_open_time,
        "close_time": close_time,
        "duration_hours": dur_hours,
        "setup_calendar_nights": setup_nights,
        "total_lot": float(tot_lot),
        "total_lot_dec": tot_lot,
        "true_lot_nights": float(true_lot_nights),
        "true_lot_nights_dec": true_lot_nights,
        "v2_lot_nights": float(v2_lot_nights),
        "v2_lot_nights_dec": v2_lot_nights,
        "lot_nights_delta_dec": true_lot_nights - v2_lot_nights,
        "exact_wavg_entry": float(exact_wavg),
        "exact_wavg_entry_dec": exact_wavg,
        "v2_rounded_k_dec": v2_rounded_k,
        "exit_price": float(exit_p),
        "exit_price_dec": exit_p,
        "direct_gross_pnl": float(direct_gross_r2),
        "direct_gross_pnl_dec": direct_gross_r2,
        "direct_gross_exact_dec": direct_gross_exact,
        "v2_excel_gross_dec": v2_excel_gross,
        "v2_pyfloat_gross_dec": v2_pyfloat_gross,
        "realized_pnl_usd": float(realized_p),
        "realized_pnl_dec": realized_p,
        "pos_realized_sum_dec": pos_realized_sum,
        "implied_cost_usd": float(implied_cost),
        "implied_cost_dec": implied_cost,
        "cost_per_true_ln": float(cost_per_true_ln) if cost_per_true_ln is not None else None,
        "swap": "UNKNOWN",
        "commission": "UNKNOWN",
        "other_costs": "UNKNOWN",
    }
    return setup_rec, leg_records


def analyze_real_costs_v2_1(
    labels: list[dict[str, str]],
    sigs_exec: dict[str, dict[str, str]],
    ds06_by_sid: dict[str, list[dict[str, str]]],
    ds07_by_sid: dict[str, list[dict[str, str]]],
    journal: dict[str, Any],
) -> dict[str, Any]:
    """Full V2.1 real cost analysis with DS-06/DS-07 cross-verification and exact discrepancy attribution."""
    # 1. Same-day vs Overnight 4-cell + full breakdown (identical ground truth to V2)
    buckets: dict[tuple[str, str, str], list[int]] = defaultdict(list)
    losing_non_stop: list[dict[str, Any]] = []
    all_legs_101: list[dict[str, Any]] = []
    ds06_07_mismatches: list[str] = []

    for r in labels:
        if r["IsCensored"] != "0":
            continue
        sid_str = r["SetupID"]
        sid = int(sid_str)
        side = sigs_exec[sid_str]["Side"]
        ev = r["FinalEvent"]
        nights = calendar_nights(r["Step1FillTime"], r["CloseTime"])
        hold_key = "same-day" if nights == 0 else "overnight"
        pnl_c = to_cents(r["FinalProfit"])
        buckets[(ev, side, hold_key)].append(pnl_c)

        if ev != "STOP" and pnl_c < 0:
            legs07 = sorted(ds07_by_sid.get(sid_str, []), key=lambda x: int(x["StepNo"]))
            legs06 = sorted(ds06_by_sid.get(sid_str, []), key=lambda x: int(x["StepNo"]))
            if len(legs07) != len(legs06):
                ds06_07_mismatches.append(f"Setup #{sid}: len(DS07)={len(legs07)} != len(DS06)={len(legs06)}")
            else:
                for l7, l6 in zip(legs07, legs06):
                    k7 = (l7["StepNo"], l7["PositionID"], l7["OpenTime"], l7["FillPrice"], l7["PositionRealizedProfit"])
                    k6 = (l6["StepNo"], l6["PositionID"], l6["OpenTime"], l6["FillPrice"], l6["PositionRealizedProfit"])
                    if k7 != k6:
                        ds06_07_mismatches.append(f"Setup #{sid} Step {l7['StepNo']}: DS07={k7} != DS06={k6}")

            setup_rec, leg_recs = compute_setup_per_leg_costs(
                setup_id=sid,
                side=side,
                final_event=ev,
                target_type=r.get("LastActiveTargetType") or r.get("BrokerTPExecutionTargetType") or "",
                max_step=int(r["MaxStep"]),
                step1_open_time=r["Step1FillTime"],
                close_time=r["CloseTime"],
                close_price_str=r["ClosePrice"],
                final_profit_str=r["FinalProfit"],
                legs=legs07,
            )
            losing_non_stop.append(setup_rec)
            all_legs_101.extend(leg_recs)

    losing_non_stop.sort(key=lambda x: (x["realized_pnl_dec"], x["setup_id"]))
    # Sort legs in the exact setup display order, then StepNo ascending
    order_rank = {s["setup_id"]: idx for idx, s in enumerate(losing_non_stop)}
    all_legs_101.sort(key=lambda x: (order_rank[x["setup_id"]], x["step_no"]))

    summary_table = []
    for ev in ("TP", "EMA", "STOP"):
        for side in ("BUY", "SELL"):
            for hold in ("same-day", "overnight"):
                vals = buckets.get((ev, side, hold), [])
                wins = [v for v in vals if v > 0]
                losses = [v for v in vals if v < 0]
                summary_table.append({
                    "event": ev,
                    "side": side,
                    "holding": hold,
                    "holding_fa": "روزانه" if hold == "same-day" else "شبانه",
                    "count": len(vals),
                    "wins": len(wins),
                    "losses": len(losses),
                    "loss_rate": round(len(losses) / len(vals), 6) if vals else 0.0,
                    "gross_profit_usd": cents_to_float(sum(wins)),
                    "gross_loss_usd": cents_to_float(sum(losses)),
                    "net_usd": cents_to_float(sum(vals)),
                })

    # Compute exact aggregate reconciliations & discrepancies vs V2
    tot_true_ln = sum((s["true_lot_nights_dec"] for s in losing_non_stop), Decimal("0"))
    tot_v2_ln = sum((s["v2_lot_nights_dec"] for s in losing_non_stop), Decimal("0"))
    ln_discrepancy_setups = [s for s in losing_non_stop if s["lot_nights_delta_dec"] != Decimal("0")]

    tot_direct_gross = sum((s["direct_gross_pnl_dec"] for s in losing_non_stop), Decimal("0"))
    tot_direct_gross_unrounded = sum((s["direct_gross_exact_dec"] for s in losing_non_stop), Decimal("0"))
    tot_v2_excel_gross = sum((s["v2_excel_gross_dec"] for s in losing_non_stop), Decimal("0"))
    tot_v2_pyfloat_gross = sum((s["v2_pyfloat_gross_dec"] for s in losing_non_stop), Decimal("0"))
    tot_realized = sum((s["realized_pnl_dec"] for s in losing_non_stop), Decimal("0"))
    tot_pos_realized = sum((s["pos_realized_sum_dec"] for s in losing_non_stop), Decimal("0"))
    tot_implied = sum((s["implied_cost_dec"] for s in losing_non_stop), Decimal("0"))

    gross_excel_diff_setups = [s for s in losing_non_stop if s["v2_excel_gross_dec"] != s["direct_gross_pnl_dec"]]
    gross_pyfloat_diff_setups = [s for s in losing_non_stop if s["v2_pyfloat_gross_dec"] != s["direct_gross_pnl_dec"]]
    gross_any_diff_setups = [
        s for s in losing_non_stop
        if s["v2_excel_gross_dec"] != s["direct_gross_pnl_dec"]
        or s["v2_pyfloat_gross_dec"] != s["direct_gross_pnl_dec"]
    ]

    weighted_cost_per_true_ln = _r2(tot_implied / tot_true_ln) if tot_true_ln > 0 else Decimal("0")
    weighted_cost_per_v2_ln = _r2(tot_implied / tot_v2_ln) if tot_v2_ln > 0 else Decimal("0")

    return {
        "summary_table": summary_table,
        "losing_non_stop": losing_non_stop,
        "legs_101": all_legs_101,
        "ds06_07_mismatches": ds06_07_mismatches,
        "reconciliation": {
            "setups_count": len(losing_non_stop),
            "legs_count": len(all_legs_101),
            "true_lot_nights": str(tot_true_ln),
            "v2_lot_nights": str(tot_v2_ln),
            "lot_nights_delta": str(tot_true_ln - tot_v2_ln),
            "lot_nights_discrepant_setups": len(ln_discrepancy_setups),
            "direct_gross_pnl": str(tot_direct_gross),
            "direct_gross_pnl_unrounded": str(tot_direct_gross_unrounded),
            "v2_excel_gross_pnl": str(tot_v2_excel_gross),
            "v2_pyfloat_gross_pnl": str(tot_v2_pyfloat_gross),
            "gross_excel_diff_count": len(gross_excel_diff_setups),
            "gross_pyfloat_diff_count": len(gross_pyfloat_diff_setups),
            "gross_any_diff_count": len(gross_any_diff_setups),
            "realized_pnl_labels": str(tot_realized),
            "realized_pnl_positions_sum": str(tot_pos_realized),
            "implied_non_price_cost": str(tot_implied),
            "weighted_cost_per_true_lot_night": str(weighted_cost_per_true_ln),
            "weighted_cost_per_v2_lot_night": str(weighted_cost_per_v2_ln),
            "swap_status": "UNKNOWN",
            "commission_status": "UNKNOWN",
            "other_unproven_costs_status": "UNKNOWN",
            "commission_zero_mentions_in_margin_errors": journal["commission_account_state_lines"],
            "swap_mentions_in_log": journal["swap_mentions_in_log"],
        },
        "lot_nights_discrepancy_list": [
            {
                "setup_id": s["setup_id"],
                "max_step": s["max_step"],
                "setup_calendar_nights": s["setup_calendar_nights"],
                "total_lot": str(s["total_lot_dec"]),
                "v2_lot_nights": str(s["v2_lot_nights_dec"]),
                "true_lot_nights": str(s["true_lot_nights_dec"]),
                "delta": str(s["lot_nights_delta_dec"]),
            }
            for s in sorted(ln_discrepancy_setups, key=lambda x: (x["lot_nights_delta_dec"], x["setup_id"]))
        ],
        "gross_pnl_discrepancy_list": [
            {
                "setup_id": s["setup_id"],
                "max_step": s["max_step"],
                "v2_rounded_k": str(s["v2_rounded_k_dec"]),
                "exact_wavg": f"{s['exact_wavg_entry_dec']:.6f}",
                "v2_excel_gross": str(s["v2_excel_gross_dec"]),
                "v2_pyfloat_gross": str(s["v2_pyfloat_gross_dec"]),
                "direct_exact_gross": str(s["direct_gross_pnl_dec"]),
                "excel_minus_direct": str(s["v2_excel_gross_dec"] - s["direct_gross_pnl_dec"]),
                "pyfloat_minus_direct": str(s["v2_pyfloat_gross_dec"] - s["direct_gross_pnl_dec"]),
            }
            for s in sorted(gross_any_diff_setups, key=lambda x: x["setup_id"])
        ],
    }
