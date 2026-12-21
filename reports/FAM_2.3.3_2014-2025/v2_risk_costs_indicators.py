"""Real-cost forensics, Account Risk/Balance Curve, and Entry-Time Indicator Analytics for FAM Audit V2.

Strict engineering invariants:
- Monetary arithmetic uses exact integer cents & Decimal (zero float accumulation drift).
- Swap & Commission are explicitly reported as UNKNOWN where not exported in archive/log.
- Realized Balance Drawdown is strictly separated from Account Equity Drawdown (which is UNKNOWN
  because tick-by-tick account equity history does not exist in the archive).
- Entry-time indicator analysis uses ONLY Step1/signal-time features (zero future leakage),
  1 observation per independent setup (N=5,742), and makes zero out-of-sample profitability claims.
"""
from __future__ import annotations

import datetime as dt
import math
from collections import Counter, defaultdict
from decimal import Decimal, ROUND_HALF_UP
from pathlib import Path
from typing import Any

from v2_common import (
    CONTRACT_OZ_PER_LOT,
    GANN_TFS,
    INITIAL_DEPOSIT_CENTS,
    STEP_LOT_MAP,
    calendar_nights,
    cents_to_float,
    describe_values,
    duration_hours,
    find_dataset_file,
    iter_csv_dicts,
    parse_mt5_dt,
    percentile_sorted,
    safe_float,
    to_cents,
)


# ---------------------------------------------------------------------------
# 1. REAL COSTS ANALYSIS (Requirement #3)
# ---------------------------------------------------------------------------

def analyze_real_costs(
    labels: list[dict[str, str]],
    sigs_exec: dict[str, dict[str, str]],
    ds07_by_sid: dict[str, list[dict[str, str]]],
    journal: dict[str, Any],
) -> dict[str, Any]:
    """Reproduce Same-Day vs Overnight TP findings & build 101-row losing TP/EMA ledger."""
    # Table 1: Same-day vs Overnight breakdown by FinalEvent & Side
    buckets: dict[tuple[str, str, str], dict[str, Any]] = {}
    for ev in ("TP", "EMA", "STOP"):
        for sd in ("BUY", "SELL"):
            for b in ("same-day", "overnight"):
                buckets[(ev, sd, b)] = {
                    "event": ev,
                    "side": sd,
                    "holding": b,
                    "count": 0,
                    "wins": 0,
                    "losses": 0,
                    "pos_cents": 0,
                    "neg_cents": 0,
                    "net_cents": 0,
                }

    losing_non_stop: list[dict[str, Any]] = []

    for r in labels:
        if r["IsCensored"] != "0":
            continue
        sid = r["SetupID"]
        side = sigs_exec[sid]["Side"]
        ev = r["FinalEvent"]
        open_ts = r["Step1FillTime"]
        close_ts = r["CloseTime"]
        nights = calendar_nights(open_ts, close_ts)
        hold_key = "same-day" if nights == 0 else "overnight"
        pnl_c = to_cents(r["FinalProfit"])

        b = buckets[(ev, side, hold_key)]
        b["count"] += 1
        if pnl_c > 0:
            b["wins"] += 1
            b["pos_cents"] += pnl_c
        elif pnl_c < 0:
            b["losses"] += 1
            b["neg_cents"] += pnl_c
        b["net_cents"] += pnl_c

        # Collect ALL 100 losing TP + 1 losing EMA (#1277)
        if ev in ("TP", "EMA") and pnl_c < 0:
            legs = sorted(ds07_by_sid.get(sid, []), key=lambda x: int(x["StepNo"]))
            total_lot = Decimal("0")
            weighted_px_num = Decimal("0")
            for leg in legs:
                st = int(leg["StepNo"])
                lot = STEP_LOT_MAP[st]
                fill_px = Decimal(leg["FillPrice"])
                total_lot += lot
                weighted_px_num += lot * fill_px
            avg_entry = (weighted_px_num / total_lot).quantize(Decimal("0.001"), rounding=ROUND_HALF_UP) if total_lot > 0 else Decimal("0")

            # Exit price: BrokerTPExecutionPrice when present & >0, else ClosePrice
            tp_px_str = (r.get("BrokerTPExecutionPrice") or "").strip()
            close_px_str = (r.get("ClosePrice") or "").strip()
            exit_px_dec = Decimal(tp_px_str) if (tp_px_str and Decimal(tp_px_str) > 0) else Decimal(close_px_str or "0")
            sign = Decimal("1") if side == "BUY" else Decimal("-1")
            px_diff = (exit_px_dec - avg_entry) * sign
            gross_usd = (total_lot * CONTRACT_OZ_PER_LOT * px_diff).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
            realized_usd = Decimal(pnl_c) / Decimal("100")
            implied_cost = (realized_usd - gross_usd).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
            lot_nights = total_lot * Decimal(nights)
            cost_per_lot_night = (
                float((implied_cost / lot_nights).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))
                if lot_nights > 0
                else None
            )

            losing_non_stop.append({
                "setup_id": int(sid),
                "side": side,
                "final_event": ev,
                "target_type": r["BrokerTPExecutionTargetType"],
                "max_step": int(r["MaxStep"]),
                "open_time": open_ts,
                "close_time": close_ts,
                "duration_hours": duration_hours(open_ts, close_ts),
                "calendar_nights": nights,
                "total_lot": float(total_lot),
                "avg_entry_price": float(avg_entry),
                "exit_price": float(exit_px_dec),
                "price_diff_per_oz": float(px_diff.quantize(Decimal("0.001"), rounding=ROUND_HALF_UP)),
                "gross_price_pnl_usd": float(gross_usd),
                "realized_pnl_usd": float(realized_usd),
                "implied_non_price_cost_usd": float(implied_cost),
                "cost_per_lot_night_usd": cost_per_lot_night,
                "swap": "UNKNOWN",
                "commission": "UNKNOWN",
            })

    losing_non_stop.sort(key=lambda x: (x["realized_pnl_usd"], x["setup_id"]))

    # Strict sanity assertions matching verified ground truth
    assert buckets[("TP", "BUY", "same-day")]["count"] == 2523
    assert buckets[("TP", "BUY", "same-day")]["losses"] == 0
    assert buckets[("TP", "BUY", "overnight")]["count"] == 187
    assert buckets[("TP", "BUY", "overnight")]["losses"] == 100
    assert buckets[("TP", "SELL", "same-day")]["count"] == 2627
    assert buckets[("TP", "SELL", "same-day")]["losses"] == 0
    assert buckets[("TP", "SELL", "overnight")]["count"] == 296
    assert buckets[("TP", "SELL", "overnight")]["losses"] == 0
    assert len(losing_non_stop) == 101

    summary_rows = []
    for key in (
        ("TP", "BUY", "same-day"),
        ("TP", "BUY", "overnight"),
        ("TP", "SELL", "same-day"),
        ("TP", "SELL", "overnight"),
        ("EMA", "BUY", "same-day"),
        ("EMA", "BUY", "overnight"),
        ("EMA", "SELL", "same-day"),
        ("EMA", "SELL", "overnight"),
        ("STOP", "BUY", "same-day"),
        ("STOP", "BUY", "overnight"),
        ("STOP", "SELL", "same-day"),
        ("STOP", "SELL", "overnight"),
    ):
        b = buckets[key]
        summary_rows.append({
            **b,
            "pos_usd": cents_to_float(b["pos_cents"]),
            "neg_usd": cents_to_float(b["neg_cents"]),
            "net_usd": cents_to_float(b["net_cents"]),
            "loss_rate": round(b["losses"] / b["count"], 6) if b["count"] else 0.0,
        })

    return {
        "summary_table": summary_rows,
        "losing_non_stop": losing_non_stop,
        "swap_available": False,
        "commission_per_deal_available": False,
        "journal_swap_mentions": journal["swap_mentions_in_log"],
        "journal_account_state_commission_lines": journal["commission_account_state_lines"],
    }


# ---------------------------------------------------------------------------
# 2. ACCOUNT RISK & REALIZED BALANCE CURVE (Requirement #4)
# ---------------------------------------------------------------------------

def analyze_account_risk(
    labels: list[dict[str, str]],
    features_by_sid: dict[str, dict[str, str]],
    sigs_exec: dict[str, dict[str, str]],
    journal: dict[str, Any],
) -> dict[str, Any]:
    """Compute realized balance curve by real CloseTime, DD, stop spacing, margin errors & #5742."""
    # Sort finalized setups strictly by real CloseTime (tie-break by SetupID)
    closed_rows = [r for r in labels if r["IsCensored"] == "0"]
    closed_rows.sort(key=lambda r: (r["CloseTime"], int(r["SetupID"])))

    bal_c = INITIAL_DEPOSIT_CENTS
    peak_c = INITIAL_DEPOSIT_CENTS
    peak_dt = parse_mt5_dt("2014.01.03 00:00:00")

    max_dd_usd_c_pre = 0
    max_dd_pct_pre = 0.0
    max_dd_pre_peak_c = peak_c
    max_dd_pre_trough_c = bal_c
    max_dd_pre_trough_time = ""
    max_dd_pre_peak_time = "2014.01.03 00:00:00"

    # Underwater / recovery tracking
    in_dd = False
    dd_start_dt = peak_dt
    dd_start_idx = 0
    longest_recovered_days = 0.0
    longest_recovered_trades = 0
    longest_recovered_span = ""
    max_unrecovered_days = 0.0
    max_unrecovered_trades = 0
    max_unrecovered_start = ""

    curve_rows: list[dict[str, Any]] = []
    consec_stops = 0
    max_consec_stops = 0
    max_consec_stops_time = ""

    # Stop-to-stop metrics
    stop_intervals: list[dict[str, Any]] = []
    prev_stop_dt: dt.datetime | None = None
    prev_stop_sid: int | None = None
    cum_between_stops_c = 0
    setups_between_stops = 0

    # PnL histogram buckets
    hist_defs = [
        ("کمتر از -300$", lambda c: c < -30000),
        ("-300$ تا -250$", lambda c: -30000 <= c < -25000),
        ("-250$ تا -50$", lambda c: -25000 <= c < -5000),
        ("-50$ تا -10$", lambda c: -5000 <= c < -1000),
        ("-10$ تا 0$", lambda c: -1000 <= c < 0),
        ("0$ تا +2$", lambda c: 0 <= c < 200),
        ("+2$ تا +5$", lambda c: 200 <= c < 500),
        ("+5$ تا +10$", lambda c: 500 <= c < 1000),
        ("+10$ تا +25$", lambda c: 1000 <= c < 2500),
        ("+25$ تا +50$", lambda c: 2500 <= c < 5000),
        ("بیش از +50$", lambda c: c >= 5000),
    ]
    pnl_hist: dict[str, dict[str, Any]] = {lbl: {"bucket": lbl, "n": 0, "net_cents": 0} for lbl, _ in hist_defs}

    for seq, r in enumerate(closed_rows, 1):
        sid = int(r["SetupID"])
        side = sigs_exec[r["SetupID"]]["Side"]
        ev = r["FinalEvent"]
        ms = int(r["MaxStep"])
        close_ts = r["CloseTime"]
        cdt = parse_mt5_dt(close_ts)
        pnl_c = to_cents(r["FinalProfit"])

        for lbl, pred in hist_defs:
            if pred(pnl_c):
                pnl_hist[lbl]["n"] += 1
                pnl_hist[lbl]["net_cents"] += pnl_c
                break

        bal_c += pnl_c
        if bal_c >= peak_c:
            if in_dd and cdt is not None and dd_start_dt is not None:
                rec_days = (cdt - dd_start_dt).total_seconds() / 86400.0
                rec_trades = seq - dd_start_idx
                if rec_days > longest_recovered_days:
                    longest_recovered_days = rec_days
                    longest_recovered_trades = rec_trades
                    longest_recovered_span = f"{dd_start_dt.strftime('%Y.%m.%d')} → {cdt.strftime('%Y.%m.%d')}"
            peak_c = bal_c
            peak_dt = cdt
            in_dd = False
        else:
            if not in_dd:
                in_dd = True
                dd_start_dt = peak_dt
                dd_start_idx = seq - 1

        dd_c = peak_c - bal_c  # >= 0
        dd_pct = (dd_c / peak_c) if peak_c > 0 else 0.0
        days_under = round((cdt - peak_dt).total_seconds() / 86400.0, 2) if (cdt and peak_dt and dd_c > 0) else 0.0

        if dd_c > max_dd_usd_c_pre:
            max_dd_usd_c_pre = dd_c
            max_dd_pre_peak_c = peak_c
            max_dd_pre_trough_c = bal_c
            max_dd_pre_trough_time = close_ts
            max_dd_pre_peak_time = peak_dt.strftime("%Y.%m.%d %H:%M:%S") if peak_dt else ""
        if dd_pct > max_dd_pct_pre:
            max_dd_pct_pre = dd_pct

        if ev == "STOP":
            consec_stops += 1
            if consec_stops > max_consec_stops:
                max_consec_stops = consec_stops
                max_consec_stops_time = close_ts
            gap_days = round((cdt - prev_stop_dt).total_seconds() / 86400.0, 2) if (cdt and prev_stop_dt) else None
            gap_hours = round((cdt - prev_stop_dt).total_seconds() / 3600.0, 2) if (cdt and prev_stop_dt) else None
            stop_intervals.append({
                "stop_no": len(stop_intervals) + 1,
                "setup_id": sid,
                "close_time": close_ts,
                "side": side,
                "max_step": ms,
                "stop_pnl_usd": cents_to_float(pnl_c),
                "prev_stop_setup": prev_stop_sid,
                "gap_days": gap_days,
                "gap_hours": gap_hours,
                "setups_between": setups_between_stops,
                "cum_pnl_between_usd": cents_to_float(cum_between_stops_c),
                "net_cycle_usd": cents_to_float(cum_between_stops_c + pnl_c),
                "balance_after_usd": cents_to_float(bal_c),
                "consec_stop_streak": consec_stops,
            })
            prev_stop_dt = cdt
            prev_stop_sid = sid
            cum_between_stops_c = 0
            setups_between_stops = 0
        else:
            consec_stops = 0
            cum_between_stops_c += pnl_c
            setups_between_stops += 1

        curve_rows.append({
            "seq": seq,
            "setup_id": sid,
            "close_time": close_ts,
            "side": side,
            "max_step": ms,
            "final_event": ev,
            "pnl_usd": cents_to_float(pnl_c),
            "balance_usd": cents_to_float(bal_c),
            "peak_usd": cents_to_float(peak_c),
            "dd_usd": cents_to_float(-dd_c),
            "dd_pct": round(-dd_pct, 6),
            "days_underwater": days_under,
            "consec_stops": consec_stops,
        })

    # Append Setup #5742 Broker Stop-Out at 2025.10.27 11:36:00 (-$242.57 -> $13.92)
    stop_out_legs = [
        {"order": "#40420", "deal_close": "#23289", "step": 1, "lot": Decimal("0.01"), "entry": Decimal("4067.235"), "exit": Decimal("4025.875")},
        {"order": "#40421", "deal_close": "#23288", "step": 2, "lot": Decimal("0.02"), "entry": Decimal("4062.575"), "exit": Decimal("4025.875")},
        {"order": "#40422", "deal_close": "#23287", "step": 3, "lot": Decimal("0.03"), "entry": Decimal("4051.892"), "exit": Decimal("4025.875")},
        {"order": "#40423", "deal_close": "#23286", "step": 4, "lot": Decimal("0.04"), "entry": Decimal("4038.315"), "exit": Decimal("4025.875")},
    ]
    legs_5742_out = []
    tot_5742_c = 0
    for lg in stop_out_legs:
        pnl_dec = (lg["lot"] * CONTRACT_OZ_PER_LOT * (lg["exit"] - lg["entry"])).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
        pnl_c_leg = int(pnl_dec * 100)
        tot_5742_c += pnl_c_leg
        legs_5742_out.append({
            "order": lg["order"],
            "deal_close": lg["deal_close"],
            "step": lg["step"],
            "lot": float(lg["lot"]),
            "entry": float(lg["entry"]),
            "exit": float(lg["exit"]),
            "pnl_usd": float(pnl_dec),
        })
    assert tot_5742_c == -24257, f"Expected -24257 cents for #5742, got {tot_5742_c}"

    bal_after_so_c = bal_c + tot_5742_c  # 25649 - 24257 = 1392 ($13.92)
    assert bal_after_so_c == 1392, f"Expected $13.92 final balance, got {bal_after_so_c}"
    so_dt = parse_mt5_dt("2025.10.27 11:36:00")
    dd_so_c = peak_c - bal_after_so_c
    dd_so_pct = dd_so_c / peak_c if peak_c > 0 else 0.0
    days_under_so = round((so_dt - peak_dt).total_seconds() / 86400.0, 2) if (so_dt and peak_dt) else 0.0

    if in_dd and so_dt and dd_start_dt:
        max_unrecovered_days = round((so_dt - dd_start_dt).total_seconds() / 86400.0, 2)
        max_unrecovered_trades = len(closed_rows) + 1 - dd_start_idx
        max_unrecovered_start = dd_start_dt.strftime("%Y.%m.%d %H:%M:%S")

    # Add #5742 as final stop-out row on curve & stop_intervals
    curve_rows.append({
        "seq": len(closed_rows) + 1,
        "setup_id": 5742,
        "close_time": "2025.10.27 11:36:00",
        "side": "BUY",
        "max_step": 4,
        "final_event": "BROKER_STOP_OUT (EOT_OPEN)",
        "pnl_usd": cents_to_float(tot_5742_c),
        "balance_usd": cents_to_float(bal_after_so_c),
        "peak_usd": cents_to_float(peak_c),
        "dd_usd": cents_to_float(-dd_so_c),
        "dd_pct": round(-dd_so_pct, 6),
        "days_underwater": days_under_so,
        "consec_stops": consec_stops + 1,
    })

    # Partial equity snapshots observed ONLY at Step1 entry (DS-05a) & 74 margin rejections (journal)
    entry_float_dds = []
    worst_entry_snap = None
    for sid, frow in features_by_sid.items():
        b_v = safe_float(frow.get("Balance"))
        e_v = safe_float(frow.get("Equity"))
        if b_v is not None and e_v is not None:
            fdd = b_v - e_v
            entry_float_dds.append(fdd)
            if worst_entry_snap is None or fdd > worst_entry_snap["float_dd"]:
                worst_entry_snap = {"setup_id": int(sid), "time": frow["Step1FillTime"], "balance": b_v, "equity": e_v, "float_dd": round(fdd, 2)}

    # Worst single-setup MAE from DS-05b
    worst_setup_mae = None
    for r in labels:
        mae_v = safe_float(r.get("MAEMoney"))
        if mae_v is not None:
            if worst_setup_mae is None or abs(mae_v) > abs(worst_setup_mae["mae"]):
                worst_setup_mae = {"setup_id": int(r["SetupID"]), "event": r["FinalEvent"], "max_step": int(r["MaxStep"]), "mae": round(mae_v, 2)}

    # Margin rejection summary (74 events)
    nems = journal["margin_rejections"]
    nem_by_side_lot = Counter((x["side"], x.get("lot")) for x in nems)
    nem_bals = [x["balance"] for x in nems if x.get("balance") is not None]
    nem_eqs = [x["equity"] for x in nems if x.get("equity") is not None]
    nem_fm = [x["free_margin"] for x in nems if x.get("free_margin") is not None]

    # Step 4 & 5 progression/risk funnel
    step_counts = {st: sum(1 for r in labels if int(r["MaxStep"]) >= st) for st in range(1, 6)}
    step_exact = {st: sum(1 for r in labels if int(r["MaxStep"]) == st) for st in range(1, 6)}
    step_stops = {st: sum(1 for r in labels if int(r["MaxStep"]) == st and r["FinalEvent"] == "STOP") for st in range(1, 6)}
    step_pnl_c = {
        st: sum(to_cents(r["FinalProfit"]) for r in labels if int(r["MaxStep"]) == st and r["IsCensored"] == "0")
        for st in range(1, 6)
    }

    stop_gaps_days = [x["gap_days"] for x in stop_intervals if x["gap_days"] is not None]
    between_pnls = [x["cum_pnl_between_usd"] for x in stop_intervals[1:]]

    return {
        "curve": curve_rows,
        "summary": {
            "initial_deposit_usd": 10000.00,
            "pre_stop_out_balance_usd": cents_to_float(bal_c),
            "post_stop_out_balance_usd": cents_to_float(bal_after_so_c),
            "peak_realized_balance_usd": cents_to_float(peak_c),
            "peak_realized_balance_time": max_dd_pre_peak_time,
            "max_balance_dd_pre_usd": cents_to_float(-max_dd_usd_c_pre),
            "max_balance_dd_pre_pct": round(-max_dd_pct_pre, 6),
            "max_balance_dd_pre_trough_time": max_dd_pre_trough_time,
            "max_balance_dd_post_usd": cents_to_float(-dd_so_c),
            "max_balance_dd_post_pct": round(-dd_so_pct, 6),
            "longest_recovered_dd_days": round(longest_recovered_days, 2),
            "longest_recovered_dd_trades": longest_recovered_trades,
            "longest_recovered_dd_span": longest_recovered_span,
            "unrecovered_final_dd_days": max_unrecovered_days,
            "unrecovered_final_dd_trades": max_unrecovered_trades,
            "unrecovered_final_dd_start": max_unrecovered_start,
            "max_consecutive_stops": max_consec_stops,
            "max_consecutive_stops_time": max_consec_stops_time,
            "stop_gap_days_stats": describe_values(stop_gaps_days, 2),
            "between_stops_pnl_stats": describe_values(between_pnls, 2),
            "equity_dd_tick_level": "UNKNOWN (تاریخچه کامل تیک‌به‌تیک Equity در آرشیو وجود ندارد)",
            "observed_max_entry_floating_dd": worst_entry_snap,
            "observed_worst_setup_mae": worst_setup_mae,
            "observed_min_equity_at_margin_err": min(nem_eqs) if nem_eqs else None,
        },
        "stop_intervals": stop_intervals,
        "pnl_histogram": [
            {"bucket": d["bucket"], "n": d["n"], "share": round(d["n"] / len(closed_rows), 6), "net_usd": cents_to_float(d["net_cents"])}
            for d in pnl_hist.values()
        ],
        "step_funnel": [
            {
                "step": st,
                "reached": step_counts[st],
                "exact_max_step": step_exact[st],
                "cond_reach_from_prev": round(step_counts[st] / step_counts[st - 1], 6) if st > 1 else 1.0,
                "reach_of_all": round(step_counts[st] / step_counts[1], 6),
                "stops": step_stops[st],
                "stop_rate_exact": round(step_stops[st] / step_exact[st], 6) if step_exact[st] else 0.0,
                "net_usd": cents_to_float(step_pnl_c[st]),
            }
            for st in range(1, 6)
        ],
        "margin_summary": {
            "total_rejections": len(nems),
            "first_time": nems[0]["time"] if nems else "",
            "last_time": nems[-1]["time"] if nems else "",
            "by_side_lot": [
                {"side": k[0], "lot": k[1], "count": v}
                for k, v in sorted(nem_by_side_lot.items(), key=lambda kv: (kv[0][0], kv[0][1] or 0))
            ],
            "min_balance": min(nem_bals) if nem_bals else None,
            "max_balance": max(nem_bals) if nem_bals else None,
            "min_equity": min(nem_eqs) if nem_eqs else None,
            "max_equity": max(nem_eqs) if nem_eqs else None,
            "min_free_margin": min(nem_fm) if nem_fm else None,
            "max_free_margin": max(nem_fm) if nem_fm else None,
        },
        "setup_5742_legs": legs_5742_out,
    }


# ---------------------------------------------------------------------------
# 3. ENTRY-TIME INDICATOR PREDICTIVE ANALYSIS (Requirement #5, Zero Future Leakage)
# ---------------------------------------------------------------------------

def analyze_entry_indicators(
    labels: list[dict[str, str]],
    features_by_sid: dict[str, dict[str, str]],
    sigs_exec: dict[str, dict[str, str]],
    gann_by_sid: dict[str, dict[str, dict[str, str]]],
) -> dict[str, Any]:
    """Analyze pure entry-time indicators across MaxStep=1..5, STOP, Broker Stop-Out & quantiles.

    Zero future leakage: uses ONLY Step1 fill-time features (DS-05a, shift=1), signal-time Gann
    snapshot (DS-03), and signal-time divergence geometry (DS-10). One row per executed setup (5,742).
    """
    # Build 1 clean feature record per executed setup (5,742)
    records: list[dict[str, Any]] = []
    for r in labels:
        sid = r["SetupID"]
        f = features_by_sid[sid]
        sg = sigs_exec[sid]
        g = gann_by_sid.get(sid, {})
        side = sg["Side"]
        d_sign = 1.0 if side == "BUY" else -1.0
        ms = int(r["MaxStep"])
        ev = r["FinalEvent"]
        is_cens = r["IsCensored"] == "1"
        pnl_c = 0 if is_cens else to_cents(r["FinalProfit"])

        # Gann aligned count (-1 if any TF invalid, else 0..6)
        invalid_g = any((t not in g or g[t]["Valid"] != "1") for t in GANN_TFS)
        g_aligned = -1 if invalid_g else sum(1 for t in GANN_TFS if (side == "BUY") == (g[t]["PrimaryFanBullish"] == "1"))

        def gf(col: str) -> float | None:
            return safe_float(f.get(col))

        def gg(tf: str, col: str) -> float | None:
            row_t = g.get(tf)
            if not row_t or row_t.get("Valid") != "1":
                return None
            return safe_float(row_t.get(col))

        def gsig(col: str) -> float | None:
            return safe_float(sg.get(col))

        # Direction-normalized definitions (positive = aligned with trade direction / mean-reversion extremity):
        # - RSI_DirNorm: d_sign * (50 - RSI) -> positive = oversold for BUY / overbought for SELL
        # - CCI_DirNorm: d_sign * (-CCI) -> positive = negative CCI for BUY / positive CCI for SELL (oscillator extremity)
        # - DI_DirNorm:  d_sign * (DIPlus - DIMinus) -> positive = directional momentum WITH trade direction
        # - EMA200_DirNorm: d_sign * EMA200DistATR -> positive = price on WITH-trend side of EMA200
        # - BBPos_DirNorm: d_sign * (0.5 - BB_Position) -> positive = near lower band for BUY / upper band for SELL
        # - GannDist_DirNorm: d_sign * SignedDistance1x1ATR -> positive = above 1x1 for BUY / below 1x1 for SELL
        def _mul(v: float | None, s: float) -> float | None:
            return None if v is None else v * s

        def _shift_mul(v: float | None, center: float, s: float) -> float | None:
            return None if v is None else (center - v) * s

        m1_rsi, m5_rsi, h1_rsi, h4_rsi = gf("M1_RSI"), gf("M5_RSI"), gf("H1_RSI"), gf("H4_RSI")
        m1_cci, h1_cci, h4_cci = gf("M1_CCI"), gf("H1_CCI"), gf("H4_CCI")
        m1_di, h1_di, h4_di = gf("M1_DI_Signed"), gf("H1_DI_Signed"), gf("H4_DI_Signed")
        m1_ema, h1_ema, h4_ema = gf("M1_EMA200DistATR"), gf("H1_EMA200DistATR"), gf("H4_EMA200DistATR")
        m1_bbp, h1_bbp, h4_bbp = gf("M1_BB_Position"), gf("H1_BB_Position"), gf("H4_BB_Position")
        gm1, gh1, gh4 = gg("M1", "SignedDistance1x1ATR"), gg("H1", "SignedDistance1x1ATR"), gg("H4", "SignedDistance1x1ATR")

        feats = {
            # RSI
            "M1_RSI": m1_rsi,
            "M5_RSI": m5_rsi,
            "H1_RSI": h1_rsi,
            "H4_RSI": h4_rsi,
            "M1_RSI_DirNorm": _shift_mul(m1_rsi, 50.0, d_sign),
            "H1_RSI_DirNorm": _shift_mul(h1_rsi, 50.0, d_sign),
            # ATR & Spread
            "M1_ATR": gf("M1_ATR"),
            "H1_ATR": gf("H1_ATR"),
            "H4_ATR": gf("H4_ATR"),
            "ATRDistance": gf("ATRDistance"),
            "SpreadToLadderD": gf("SpreadToLadderD"),
            # ADX & DI
            "M1_ADX": gf("M1_ADX"),
            "H1_ADX": gf("H1_ADX"),
            "H4_ADX": gf("H4_ADX"),
            "M1_DI_Signed": m1_di,
            "H1_DI_Signed": h1_di,
            "H4_DI_Signed": h4_di,
            "M1_DI_DirNorm": _mul(m1_di, d_sign),
            "H1_DI_DirNorm": _mul(h1_di, d_sign),
            "DI_WithCount": gf("DI_WithCount"),
            "DI_AgainstCount": gf("DI_AgainstCount"),
            # CCI
            "M1_CCI": m1_cci,
            "H1_CCI": h1_cci,
            "H4_CCI": h4_cci,
            "M1_CCI_DirNorm": _mul(m1_cci, -d_sign),
            "H1_CCI_DirNorm": _mul(h1_cci, -d_sign),
            # EMA
            "M1_EMA200DistATR": m1_ema,
            "H1_EMA200DistATR": h1_ema,
            "H4_EMA200DistATR": h4_ema,
            "M1_EMA200_DirNorm": _mul(m1_ema, d_sign),
            "H1_EMA200_DirNorm": _mul(h1_ema, d_sign),
            "H4_EMA200_DirNorm": _mul(h4_ema, d_sign),
            "MTFEMA200Align": gf("MTFEMA200Align"),
            "CounterEMA200": gf("CounterEMA200"),
            # Bollinger Bands
            "M1_BB_Width_ATR": gf("M1_BB_Width_ATR"),
            "H1_BB_Width_ATR": gf("H1_BB_Width_ATR"),
            "H4_BB_Width_ATR": gf("H4_BB_Width_ATR"),
            "M1_BB_Position": m1_bbp,
            "H1_BB_Position": h1_bbp,
            "H4_BB_Position": h4_bbp,
            "M1_BBPos_DirNorm": _shift_mul(m1_bbp, 0.5, d_sign),
            "H1_BBPos_DirNorm": _shift_mul(h1_bbp, 0.5, d_sign),
            # Gann
            "GannAlignedCount": float(g_aligned) if g_aligned >= 0 else None,
            "Gann_M1_Dist1x1ATR": gm1,
            "Gann_H1_Dist1x1ATR": gh1,
            "Gann_H4_Dist1x1ATR": gh4,
            "Gann_M1_DirNorm": _mul(gm1, d_sign),
            "Gann_H1_DirNorm": _mul(gh1, d_sign),
            "Gann_H4_DirNorm": _mul(gh4, d_sign),
            # Divergence Geometry
            "DivSpan": gf("DivSpan"),
            "DivGapRatio": gf("DivGapRatio"),
            "PriceDivStrength": gf("PriceDivStrength"),
            "RSIDivStrength": gf("RSIDivStrength"),
            "DivergenceAngle": gf("DivergenceAngle"),
            "PriceSpreadATR14": gsig("PriceSpreadATR14"),
            "MinPromATR14": gsig("MinPromATR14"),
            "GapSymmetry": gsig("GapSymmetry"),
        }

        records.append({
            "setup_id": int(sid),
            "side": side,
            "max_step": ms,
            "final_event": ev,
            "is_censored": is_cens,
            "pnl_cents": pnl_c,
            "feats": feats,
        })

    # Indicator catalog for Group Comparison table
    indicator_specs: list[tuple[str, str, str, str]] = [
        # (family, key_all_dirnorm, key_side_raw, label_fa)
        ("RSI", "M1_RSI_DirNorm", "M1_RSI", "RSI تایم M1 (نرمال‌شده: ۵۰−RSI برای خرید / RSI−۵۰ برای فروش)"),
        ("RSI", "H1_RSI_DirNorm", "H1_RSI", "RSI تایم H1 (نرمال‌شده جهتی)"),
        ("ATR", "M1_ATR", "M1_ATR", "ATR تایم M1"),
        ("ATR", "H1_ATR", "H1_ATR", "ATR تایم H1"),
        ("ATR", "H4_ATR", "H4_ATR", "ATR تایم H4"),
        ("ATR", "ATRDistance", "ATRDistance", "فاصله پایه نردبان (ATRDistance)"),
        ("ATR", "SpreadToLadderD", "SpreadToLadderD", "نسبت اسپرد به فاصله نردبان"),
        ("ADX/DI", "M1_ADX", "M1_ADX", "ADX تایم M1"),
        ("ADX/DI", "H1_ADX", "H1_ADX", "ADX تایم H1"),
        ("ADX/DI", "H4_ADX", "H4_ADX", "ADX تایم H4"),
        ("ADX/DI", "M1_DI_DirNorm", "M1_DI_Signed", "تفاضل +DI/−DI تایم M1 (نرمال‌شده هم‌جهت)"),
        ("ADX/DI", "H1_DI_DirNorm", "H1_DI_Signed", "تفاضل +DI/−DI تایم H1 (نرمال‌شده هم‌جهت)"),
        ("ADX/DI", "DI_WithCount", "DI_WithCount", "تعداد تایم‌فریم DI همسو"),
        ("CCI", "M1_CCI_DirNorm", "M1_CCI", "CCI تایم M1 (نرمال‌شده اکستریم جهتی)"),
        ("CCI", "H1_CCI_DirNorm", "H1_CCI", "CCI تایم H1 (نرمال‌شده اکستریم جهتی)"),
        ("EMA", "M1_EMA200_DirNorm", "M1_EMA200DistATR", "فاصله قیمت از EMA200 تایم M1 برحسب ATR (نرمال‌شده هم‌روند)"),
        ("EMA", "H1_EMA200_DirNorm", "H1_EMA200DistATR", "فاصله قیمت از EMA200 تایم H1 برحسب ATR (نرمال‌شده هم‌روند)"),
        ("EMA", "H4_EMA200_DirNorm", "H4_EMA200DistATR", "فاصله قیمت از EMA200 تایم H4 برحسب ATR (نرمال‌شده هم‌روند)"),
        ("EMA", "CounterEMA200", "CounterEMA200", "ورود خلاف EMA200 (۰/۱)"),
        ("Bollinger", "M1_BB_Width_ATR", "M1_BB_Width_ATR", "پهنای بولینگر M1 برحسب ATR"),
        ("Bollinger", "H1_BB_Width_ATR", "H1_BB_Width_ATR", "پهنای بولینگر H1 برحسب ATR"),
        ("Bollinger", "M1_BBPos_DirNorm", "M1_BB_Position", "موقعیت در باند بولینگر M1 (نرمال‌شده جهتی)"),
        ("Bollinger", "H1_BBPos_DirNorm", "H1_BB_Position", "موقعیت در باند بولینگر H1 (نرمال‌شده جهتی)"),
        ("Gann", "GannAlignedCount", "GannAlignedCount", "تعداد تایم‌فریم فن گن همسو (۰ تا ۶)"),
        ("Gann", "Gann_M1_DirNorm", "Gann_M1_Dist1x1ATR", "فاصله گن ۱×۱ تایم M1 برحسب ATR (نرمال‌شده جهتی)"),
        ("Gann", "Gann_H1_DirNorm", "Gann_H1_Dist1x1ATR", "فاصله گن ۱×۱ تایم H1 برحسب ATR (نرمال‌شده جهتی)"),
        ("Gann", "Gann_H4_DirNorm", "Gann_H4_Dist1x1ATR", "فاصله گن ۱×۱ تایم H4 برحسب ATR (نرمال‌شده جهتی)"),
        ("Divergence", "DivSpan", "DivSpan", "طول کل واگرایی (تعداد کندل P1 تا P3)"),
        ("Divergence", "DivGapRatio", "DivGapRatio", "نسبت فاصله پیوت‌ها (Gap23/Gap12)"),
        ("Divergence", "PriceDivStrength", "PriceDivStrength", "قدرت قیمتی واگرایی"),
        ("Divergence", "RSIDivStrength", "RSIDivStrength", "قدرت RSI واگرایی"),
        ("Divergence", "DivergenceAngle", "DivergenceAngle", "زاویه هندسی واگرایی"),
        ("Divergence", "PriceSpreadATR14", "PriceSpreadATR14", "گستره قیمتی واگرایی برحسب ATR14"),
        ("Divergence", "MinPromATR14", "MinPromATR14", "حداقل برجستگی پیوت برحسب ATR14"),
        ("Divergence", "GapSymmetry", "GapSymmetry", "تقارن فاصله پیوت‌ها"),
    ]

    # Outcome groups (ALL requested groups explicitly covered!)
    group_defs: list[tuple[str, Any]] = [
        ("همه (کل)", lambda x: True),
        ("MaxStep=1", lambda x: x["max_step"] == 1),
        ("MaxStep=2", lambda x: x["max_step"] == 2),
        ("MaxStep=3", lambda x: x["max_step"] == 3),
        ("MaxStep=4", lambda x: x["max_step"] == 4),
        ("MaxStep=5", lambda x: x["max_step"] == 5),
        ("STOP اکسپرت", lambda x: x["final_event"] == "STOP"),
        ("Stop-Out بروکر (#5742)", lambda x: x["is_censored"]),
    ]

    group_rows: list[dict[str, Any]] = []
    for side_mode in ("ALL_DIRNORM", "BUY", "SELL"):
        sub_side = records if side_mode == "ALL_DIRNORM" else [x for x in records if x["side"] == side_mode]
        for fam, k_norm, k_raw, lbl in indicator_specs:
            fkey = k_norm if side_mode == "ALL_DIRNORM" else k_raw
            for glbl, gpred in group_defs:
                vals = [x["feats"][fkey] for x in sub_side if gpred(x) and x["feats"][fkey] is not None]
                if not vals:
                    continue
                d = describe_values(vals, 4)
                group_rows.append({
                    "side_mode": "کل (جهت‌نرمال‌شده)" if side_mode == "ALL_DIRNORM" else side_mode,
                    "family": fam,
                    "indicator": fkey,
                    "label": lbl,
                    "group": glbl,
                    **d,
                })

    # Quantile / Bucket predictive performance table (strictly descriptive, zero future leakage)
    quantile_specs: list[tuple[str, str, str]] = [
        ("RSI", "M1_RSI_DirNorm", "M1_RSI"),
        ("RSI", "H1_RSI_DirNorm", "H1_RSI"),
        ("ATR", "M1_ATR", "M1_ATR"),
        ("ATR", "H1_ATR", "H1_ATR"),
        ("ATR", "ATRDistance", "ATRDistance"),
        ("ADX/DI", "M1_ADX", "M1_ADX"),
        ("ADX/DI", "H1_ADX", "H1_ADX"),
        ("ADX/DI", "H1_DI_DirNorm", "H1_DI_Signed"),
        ("CCI", "M1_CCI_DirNorm", "M1_CCI"),
        ("CCI", "H1_CCI_DirNorm", "H1_CCI"),
        ("EMA", "M1_EMA200_DirNorm", "M1_EMA200DistATR"),
        ("EMA", "H1_EMA200_DirNorm", "H1_EMA200DistATR"),
        ("EMA", "H4_EMA200_DirNorm", "H4_EMA200DistATR"),
        ("Bollinger", "M1_BB_Width_ATR", "M1_BB_Width_ATR"),
        ("Bollinger", "H1_BB_Width_ATR", "H1_BB_Width_ATR"),
        ("Bollinger", "M1_BBPos_DirNorm", "M1_BB_Position"),
        ("Bollinger", "H1_BBPos_DirNorm", "H1_BB_Position"),
        ("Gann", "GannAlignedCount", "GannAlignedCount"),
        ("Gann", "Gann_H1_DirNorm", "Gann_H1_Dist1x1ATR"),
        ("Divergence", "DivSpan", "DivSpan"),
        ("Divergence", "RSIDivStrength", "RSIDivStrength"),
        ("Divergence", "PriceSpreadATR14", "PriceSpreadATR14"),
        ("Divergence", "MinPromATR14", "MinPromATR14"),
    ]

    quantile_rows: list[dict[str, Any]] = []
    for side_mode in ("ALL_DIRNORM", "BUY", "SELL"):
        sub_side = records if side_mode == "ALL_DIRNORM" else [x for x in records if x["side"] == side_mode]
        mode_fa = "کل (جهت‌نرمال‌شده)" if side_mode == "ALL_DIRNORM" else side_mode
        for fam, k_norm, k_raw in quantile_specs:
            fkey = k_norm if side_mode == "ALL_DIRNORM" else k_raw
            valid = [x for x in sub_side if x["feats"][fkey] is not None]
            if len(valid) < 20:
                continue
            valid.sort(key=lambda x: x["feats"][fkey])
            # Special discrete buckets for GannAlignedCount (0..6)
            if fkey == "GannAlignedCount":
                bins = []
                for gval in range(0, 7):
                    grp = [x for x in valid if int(round(x["feats"][fkey])) == gval]
                    if grp:
                        bins.append((f"همسو={gval}", grp))
            else:
                n = len(valid)
                q_cuts = [0, n // 4, n // 2, (3 * n) // 4, n]
                bins = [(f"Q{i+1}", valid[q_cuts[i] : q_cuts[i + 1]]) for i in range(4)]

            for bname, grp in bins:
                gn = len(grp)
                vmin = round(grp[0]["feats"][fkey], 4)
                vmax = round(grp[-1]["feats"][fkey], 4)
                s4p = sum(1 for x in grp if x["max_step"] >= 4)
                s5 = sum(1 for x in grp if x["max_step"] == 5)
                stp = sum(1 for x in grp if x["final_event"] == "STOP")
                closed_grp = [x for x in grp if not x["is_censored"]]
                pos_c = sum(x["pnl_cents"] for x in closed_grp if x["pnl_cents"] > 0)
                neg_c = sum(x["pnl_cents"] for x in closed_grp if x["pnl_cents"] < 0)
                net_c = pos_c + neg_c
                pf = round((-pos_c / neg_c), 3) if neg_c < 0 else None
                exp = round((net_c / 100.0) / len(closed_grp), 4) if closed_grp else None
                quantile_rows.append({
                    "side_mode": mode_fa,
                    "family": fam,
                    "indicator": fkey,
                    "bucket": bname,
                    "range_str": f"[{vmin}, {vmax}]",
                    "n": gn,
                    "step4plus_rate": round(s4p / gn, 6),
                    "step5_rate": round(s5 / gn, 6),
                    "stop_rate": round(stp / gn, 6),
                    "net_usd": cents_to_float(net_c),
                    "expectancy": exp,
                    "pf": pf,
                })

    return {
        "total_setups": len(records),
        "group_rows": group_rows,
        "quantile_rows": quantile_rows,
    }
