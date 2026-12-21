#!/usr/bin/env python3
"""
Task 2 — Independent Counterfactual Replayability Audit
Directly evaluates from raw `File2` datasets and `20261221.log` whether:
  1. Capping steps at 3 or 4,
  2. Changing step spacing and lot sizes, and
  3. Enabling real-cost breakeven (`inp_reference_be_use_real_costs=true`)
can be replayed offline without assuming any removed trade is profitable, and
explicitly proves what requires tick data or full MT5 Strategy Tester execution.
"""
from __future__ import annotations

import argparse
import csv
import json
import re
from collections import Counter, defaultdict
from decimal import Decimal, ROUND_HALF_UP
from pathlib import Path
from typing import Dict, List

CONTRACT_SIZE = Decimal("100")

RE_TS = re.compile(r"\t(\d{4}\.\d{2}\.\d{2} \d{2}:\d{2}:\d{2})\s+(.*)$")
RE_DEAL = re.compile(
    r"deal #(\d+) (buy|sell) ([\d.]+) XAUUSD at ([\d.]+) done \(based on order #(\d+)\)"
)
RE_TP_HIT = re.compile(
    r"take profit triggered #(\d+) (buy|sell) ([\d.]+) XAUUSD ([\d.]+) tp: ([\d.]+)"
)
RE_CLOSE_POS = re.compile(
    r"(?:market|instant) (buy|sell) ([\d.]+) XAUUSD, close #(\d+)"
)


def read_csv_skip_sep(path: Path, delimiter: str = ",") -> List[Dict[str, str]]:
    with open(path, "r", encoding="utf-8-sig", newline="") as f:
        first = f.readline()
        if not first.startswith("sep="):
            f.seek(0)
        return list(csv.DictReader(f, delimiter=delimiter))


def run_task2(file2_root: Path, out_dir: Path) -> Dict:
    out_dir.mkdir(parents=True, exist_ok=True)
    run_dir = (
        file2_root
        / "Files"
        / "FAM_Runs"
        / "20140103_000000_T421755000_U889_A42298BB9_XAUUSD_PERIOD_M1"
    )
    log_path = file2_root / "Files" / "20261221.log"

    labels = read_csv_skip_sep(
        run_dir / "RX_XAUUSD_RX_20140103_000000_T421755000_U889_A42298BB9_XAUUSD_PERIOD_M1_Labels.csv"
    )
    feats = {
        int(r["SetupID"]): r
        for r in read_csv_skip_sep(
            run_dir / "RX_XAUUSD_RX_20140103_000000_T421755000_U889_A42298BB9_XAUUSD_PERIOD_M1_Features.csv"
        )
    }
    pos_rows = read_csv_skip_sep(run_dir / "PositionOpenDataset_XAUUSD.csv", delimiter=",")
    ds10_rows = read_csv_skip_sep(
        run_dir / "FAM_MT5Research_TESTER_123456_XAUUSD_20140103_000000_T421755000_U889_A42298BB9_XAUUSD_PERIOD_M1_TradingDivergenceSignals.csv",
        delimiter=";",
    )
    ds05c_path = (
        run_dir
        / "RX_XAUUSD_RX_20140103_000000_T421755000_U889_A42298BB9_XAUUSD_PERIOD_M1_SetupLifecycleEvents.csv"
    )

    # 1. Exact Step 1..5 PnL Breakdown
    step_stats: Dict[int, Dict] = {
        s: {
            "MaxStep": s,
            "TotalSetups": 0,
            "ClosedSetups": 0,
            "CensoredSetups": 0,
            "StopCount": 0,
            "LosingNonStopCount": 0,
            "WinningCount": 0,
            "ClosedNetPnL_USD": Decimal("0"),
            "StopOutRealized_USD": Decimal("0"),
            "TotalIncludingStopOut_USD": Decimal("0"),
            "GrossProfit_USD": Decimal("0"),
            "GrossLossClosed_USD": Decimal("0"),
        }
        for s in range(1, 6)
    }
    for r in labels:
        s = int(r["MaxStep"])
        st = step_stats[s]
        st["TotalSetups"] += 1
        pnl = Decimal(r["FinalProfit"])
        if r["IsCensored"] == "1":
            st["CensoredSetups"] += 1
            st["StopOutRealized_USD"] += Decimal("-242.57")
            st["TotalIncludingStopOut_USD"] += Decimal("-242.57")
        else:
            st["ClosedSetups"] += 1
            st["ClosedNetPnL_USD"] += pnl
            st["TotalIncludingStopOut_USD"] += pnl
            if r["FinalEvent"] == "STOP":
                st["StopCount"] += 1
            elif pnl < 0:
                st["LosingNonStopCount"] += 1
            if pnl > 0:
                st["GrossProfit_USD"] += pnl
                st["WinningCount"] += 1
            elif pnl < 0:
                st["GrossLossClosed_USD"] += pnl

    step_csv_rows = []
    for s in range(1, 6):
        st = step_stats[s]
        step_csv_rows.append(
            {
                "MaxStep": st["MaxStep"],
                "TotalSetups": st["TotalSetups"],
                "ClosedSetups": st["ClosedSetups"],
                "CensoredSetups": st["CensoredSetups"],
                "StopCount": st["StopCount"],
                "LosingNonStopCount": st["LosingNonStopCount"],
                "WinningCount": st["WinningCount"],
                "ClosedNetPnL_USD": f"{st['ClosedNetPnL_USD']:.2f}",
                "StopOutRealized_USD": f"{st['StopOutRealized_USD']:.2f}",
                "TotalIncludingStopOut_USD": f"{st['TotalIncludingStopOut_USD']:.2f}",
                "GrossProfit_USD": f"{st['GrossProfit_USD']:.2f}",
                "GrossLossClosed_USD": f"{st['GrossLossClosed_USD']:.2f}",
            }
        )
    with open(out_dir / "task2_step_pnl_breakdown.csv", "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(step_csv_rows[0].keys()))
        w.writeheader()
        w.writerows(step_csv_rows)

    # 2. Hard-Stop-At-Step-4 and Hard-Stop-At-Step-5 Price-Only Floating Bounds
    # Exact ladder formula from 4bf0b86 L20512:
    #   L1=0.01 @ 0D, L2=0.02 @ 1D, L3=0.03 @ 3D, L4=0.04 @ 6D, L5=0.05 @ 11D
    #   Price-only floating PnL of open legs at Step 4 touch (using actual FillPrices from PositionOpenDataset)
    legs_by_sid: Dict[int, List[Dict[str, str]]] = defaultdict(list)
    for pr in pos_rows:
        legs_by_sid[int(pr["SetupID"])].append(pr)
    for sid in legs_by_sid:
        legs_by_sid[sid].sort(key=lambda x: int(x["StepNo"]))

    hard_stop_at_l4_pnl = Decimal("0")
    hard_stop_at_l4_count = 0
    hard_stop_at_l4_actual_closed = Decimal("0")
    hard_stop_at_l5_pnl = Decimal("0")
    hard_stop_at_l5_count = 0
    hard_stop_at_l5_actual_closed = Decimal("0")

    for r in labels:
        sid = int(r["SetupID"])
        ms = int(r["MaxStep"])
        direction = feats[sid]["Direction"].upper()
        legs = legs_by_sid[sid]
        if ms >= 4:
            hard_stop_at_l4_count += 1
            if r["IsCensored"] != "1":
                hard_stop_at_l4_actual_closed += Decimal(r["FinalProfit"])
            l4_px = Decimal(legs[3]["FillPrice"])
            fl = Decimal("0")
            for lg in legs[:3]:
                ep = Decimal(lg["FillPrice"])
                v = (Decimal("0.01") * int(lg["StepNo"])).quantize(Decimal("0.01"))
                fl += ((l4_px - ep) if direction == "BUY" else (ep - l4_px)) * v * CONTRACT_SIZE
            hard_stop_at_l4_pnl += fl
        if ms >= 5:
            hard_stop_at_l5_count += 1
            hard_stop_at_l5_actual_closed += Decimal(r["FinalProfit"])
            l5_px = Decimal(legs[4]["FillPrice"])
            fl = Decimal("0")
            for lg in legs[:4]:
                ep = Decimal(lg["FillPrice"])
                v = (Decimal("0.01") * int(lg["StepNo"])).quantize(Decimal("0.01"))
                fl += ((l5_px - ep) if direction == "BUY" else (ep - l5_px)) * v * CONTRACT_SIZE
            hard_stop_at_l5_pnl += fl

    # 3. Complete 3-decimal MT5 Deal Audit of All 101 Losing Non-Stop Trades (Real-Cost BE Replayability Proof)
    losing_nonstop = [
        r for r in labels if r["IsCensored"] != "1" and r["FinalEvent"] != "STOP" and Decimal(r["FinalProfit"]) < 0
    ]
    assert len(losing_nonstop) == 101, f"Expected 101 losing non-stop trades, got {len(losing_nonstop)}"
    lns_sids = {int(r["SetupID"]) for r in losing_nonstop}
    lns_tickets: Dict[int, Dict[str, str]] = {}
    for sid in lns_sids:
        for pr in legs_by_sid[sid]:
            lns_tickets[int(pr["PositionID"])] = pr
    assert len(lns_tickets) == 381, f"Expected 381 legs across 101 losing non-stop trades, got {len(lns_tickets)}"

    lns_entry: Dict[int, Tuple[Decimal, str, int]] = {}
    lns_exit: Dict[int, Tuple[Decimal, str, int]] = {}
    pending_tp_or_close: List[Tuple[int, str, Decimal]] = []  # (pos_ticket, close_side, vol)

    with open(log_path, "r", encoding="utf-16", errors="replace") as fh:
        for line_no, raw in enumerate(fh, 1):
            m_ts = RE_TS.search(raw)
            if not m_ts:
                continue
            ts, msg = m_ts.group(1), m_ts.group(2)

            if "take profit triggered #" in msg:
                m_tp = RE_TP_HIT.search(msg)
                if m_tp:
                    pt = int(m_tp.group(1))
                    if pt in lns_tickets:
                        close_side = "SELL" if m_tp.group(2) == "buy" else "BUY"
                        pending_tp_or_close.append((pt, close_side, Decimal(m_tp.group(3))))
                continue

            if "close #" in msg:
                m_cp = RE_CLOSE_POS.search(msg)
                if m_cp:
                    pt = int(m_cp.group(3))
                    if pt in lns_tickets:
                        pending_tp_or_close.append((pt, m_cp.group(1).upper(), Decimal(m_cp.group(2))))
                continue

            if "deal #" in msg and " done (based on order #" in msg:
                m_d = RE_DEAL.search(msg)
                if m_d:
                    side = m_d.group(2).upper()
                    vol = Decimal(m_d.group(3))
                    px = Decimal(m_d.group(4))
                    ord_tkt = int(m_d.group(5))
                    if ord_tkt in lns_tickets:
                        lns_entry[ord_tkt] = (px, ts, line_no)
                    elif pending_tp_or_close:
                        for idx, (pt, c_side, c_vol) in enumerate(pending_tp_or_close):
                            if c_side == side and c_vol == vol and pt not in lns_exit:
                                lns_exit[pt] = (px, ts, line_no)
                                pending_tp_or_close.pop(idx)
                                break

    assert len(lns_entry) == 381, f"Expected 381 entry deals, got {len(lns_entry)}"
    assert len(lns_exit) == 381, f"Expected 381 exit deals, got {len(lns_exit)}"

    lns_rows = []
    lns_gross_total = Decimal("0")
    lns_real_total = Decimal("0")
    lns_cost_total = Decimal("0")
    extra_moves = []
    for r in sorted(losing_nonstop, key=lambda x: int(x["SetupID"])):
        sid = int(r["SetupID"])
        direction = feats[sid]["Direction"].upper()
        legs = legs_by_sid[sid]
        gross = Decimal("0")
        tot_vol = Decimal("0")
        ov_legs = 0
        for lg in legs:
            pt = int(lg["PositionID"])
            ep, e_ts, _ = lns_entry[pt]
            xp, x_ts, _ = lns_exit[pt]
            v = (Decimal("0.01") * int(lg["StepNo"])).quantize(Decimal("0.01"))
            leg_gross = (((xp - ep) if direction == "BUY" else (ep - xp)) * v * CONTRACT_SIZE).quantize(
                Decimal("0.01"), rounding=ROUND_HALF_UP
            )
            gross += leg_gross
            tot_vol += v
            if e_ts[:10] != x_ts[:10]:
                ov_legs += 1
        gross = gross.quantize(Decimal("0.01"))
        real = Decimal(r["FinalProfit"]).quantize(Decimal("0.01"))
        cost = (real - gross).quantize(Decimal("0.01"))
        # Extra favorable price movement ($/oz) above original TP needed just to reach $0.00 net BE
        req_extra_move = (-real) / (tot_vol * CONTRACT_SIZE)
        extra_moves.append(float(req_extra_move))
        lns_gross_total += gross
        lns_real_total += real
        lns_cost_total += cost
        lns_rows.append(
            {
                "SetupID": sid,
                "Direction": direction,
                "FinalEvent": r["FinalEvent"],
                "MaxStep": int(r["MaxStep"]),
                "LegCount": len(legs),
                "OvernightLegCount": ov_legs,
                "TotalVolume": f"{tot_vol:.2f}",
                "Step1FillTime": r["Step1FillTime"],
                "CloseTime": r["CloseTime"],
                "DealPricePnL_USD": f"{gross:.2f}",
                "RealizedPnL_USD": f"{real:.2f}",
                "NonPriceCost_SwapUSD": f"{cost:.2f}",
                "RequiredExtraFavorableMove_USD_Per_Oz": f"{req_extra_move:.4f}",
            }
        )

    with open(out_dir / "task2_losing_nonstop_101_deals.csv", "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(lns_rows[0].keys()))
        w.writeheader()
        w.writerows(lns_rows)

    extra_moves_sorted = sorted(extra_moves)
    n_em = len(extra_moves_sorted)
    p50 = extra_moves_sorted[n_em // 2]
    p90 = extra_moves_sorted[int(0.90 * (n_em - 1))]
    max_row = max(lns_rows, key=lambda x: float(x["RequiredExtraFavorableMove_USD_Per_Oz"]))

    # 4. Concurrency Gate Census (DS-10) & DS-05c Discrete Event Census
    ds10_reasons = Counter(r["RejectionReason"] for r in ds10_rows)
    ds05c_events = Counter()
    ds05c_total = 0
    with open(ds05c_path, "r", encoding="utf-8-sig", newline="") as f:
        first = f.readline()
        if not first.startswith("sep="):
            f.seek(0)
        for r in csv.DictReader(f, delimiter=","):
            ds05c_events[r["EventName"]] += 1
            ds05c_total += 1

    # 5. Summary JSON with explicit offline replayability matrix
    summary = {
        "total_setups": len(labels),
        "closed_setups": sum(st["ClosedSetups"] for st in step_stats.values()),
        "closed_net_pnl_usd": f"{sum(st['ClosedNetPnL_USD'] for st in step_stats.values()):.2f}",
        "stop_out_5742_realized_usd": "-242.57",
        "total_realized_including_5742_usd": f"{sum(st['TotalIncludingStopOut_USD'] for st in step_stats.values()):.2f}",
        "hard_stop_price_only_bounds_non_executable_without_spread_swap_concurrency": {
            "liquidate_at_step4_touch_n": hard_stop_at_l4_count,
            "liquidate_at_step4_price_only_pnl_usd": f"{hard_stop_at_l4_pnl:.2f}",
            "actual_closed_step4plus_pnl_usd": f"{hard_stop_at_l4_actual_closed:.2f}",
            "actual_including_5742_step4plus_pnl_usd": f"{(hard_stop_at_l4_actual_closed + Decimal('-242.57')):.2f}",
            "liquidate_at_step5_touch_n": hard_stop_at_l5_count,
            "liquidate_at_step5_price_only_pnl_usd": f"{hard_stop_at_l5_pnl:.2f}",
            "actual_closed_step5_pnl_usd": f"{hard_stop_at_l5_actual_closed:.2f}",
        },
        "losing_nonstop_101_audit": {
            "count": len(lns_rows),
            "matched_legs": len(lns_tickets),
            "buy_count": sum(1 for r in lns_rows if r["Direction"] == "BUY"),
            "sell_count": sum(1 for r in lns_rows if r["Direction"] == "SELL"),
            "deal_price_pnl_usd": f"{lns_gross_total:.2f}",
            "realized_pnl_usd": f"{lns_real_total:.2f}",
            "non_price_swap_cost_usd": f"{lns_cost_total:.2f}",
            "required_extra_move_usd_per_oz": {
                "min": f"{extra_moves_sorted[0]:.4f}",
                "median": f"{p50:.4f}",
                "p90": f"{p90:.4f}",
                "max": f"{extra_moves_sorted[-1]:.4f}",
                "max_setup_id": int(max_row["SetupID"]),
            },
        },
        "concurrency_gate_ds10_census": dict(ds10_reasons),
        "ds05c_discrete_events_only": {
            "total_rows": ds05c_total,
            "event_counts": dict(ds05c_events),
            "contains_ohlc_or_tick_stream": False,
        },
        "replayability_verdict_matrix": {
            "cap_steps_at_3_or_4_without_hard_stop": {
                "offline_replayable": False,
                "reason": "Removing L4/L5 limit orders changes the weighted BE price and leaves a smaller basket (0.06 or 0.10 lots) open past the original TP/STOP timestamps; File2 contains zero post-CloseTime tick/OHLC paths and 872 same-direction signals depend on occupancy intervals.",
                "requires": "Tick-level Bid/Ask history + Full MT5 Strategy Tester (for concurrency, swap rollover, and $300 AccountStop interaction).",
            },
            "cap_steps_at_3_or_4_with_immediate_hard_stop_at_L4_or_L5_touch": {
                "offline_replayable": "PARTIAL_PRICE_ONLY_BOUND_ONLY",
                "reason": "Price-only floating PnL at actual L4/L5 fill price can be bounded (-$21,578.19 at L4 touch; -$20,032.04 at L5 touch), but exact Bid/Ask exit spread, accumulated swap at touch, and unlocking of 872 gated same-direction setups cannot be replayed offline without ticks + MT5.",
                "requires": "Full MT5 Strategy Tester for exact equity curve & concurrency feedback.",
            },
            "change_step_spacing_and_lot_sizes": {
                "offline_replayable": False,
                "reason": "Altering spacing or lot progression changes every L2..L5 fill timestamp, weighted BE/TP price, floating margin, broker swap accruals, AccountStop (-$300) trigger timing, and concurrency blocking. Additionally, 4bf0b86 L17633 explicitly rejects custom lot weights unless EA code is modified (out of scope).",
                "requires": "Tick-level Bid/Ask history + Full MT5 Strategy Tester (and EA source edit if custom weights are desired).",
            },
            "enable_real_cost_breakeven_inp_reference_be_use_real_costs": {
                "offline_replayable": False,
                "reason": "Shifting TP outward by $0.005..$6.880/oz (median $0.413/oz across the 101 losing non-stop trades) alters whether price reaches the higher TP before reversing into another ladder step or -$300 STOP. Neither post-CloseTime ticks nor stationary broker swap schedules exist in File2.",
                "requires": "Tick-level Bid/Ask history + Broker historical swap schedule -> Full MT5 Strategy Tester.",
            },
        },
    }
    with open(out_dir / "task2_audit_summary.json", "w", encoding="utf-8") as jf:
        json.dump(summary, jf, indent=2)
    return summary


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--file2-root", type=Path, default=Path("/tmp/fam_file2"))
    ap.add_argument("--out-dir", type=Path, default=Path("reports/independent_audit_316d0ac"))
    args = ap.parse_args()
    s = run_task2(args.file2_root, args.out_dir)
    print(json.dumps(s, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
