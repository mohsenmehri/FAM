#!/usr/bin/env python3
"""
Phase 3.1 — P0: Hard Error Corrections & Forensic Ground-Truth Verification (Items 1–4)
  P0-1: Setup #5742 close time (2025.10.27 11:36:00), real RX MFE=3.00 / MAE=297.63 / Realized=-242.57,
        and full recomputation of Same-day / Overnight / Hold-duration metrics.
  P0-2: Root-cause proof for Setup #4097 (MAEMoney=125.41 vs ACCOUNT_STOP=-307.06) and all 96 stops
        via MQ5 OnTick execution order (L53373 AccountStopCheck before L53377 ManageSetups -> L48761 UpdateDrawdown).
  P0-3: Disprove Phase 3 "Exact Upper Bound" emergency-stop claim and produce explicit assumption-tagged bounds.
  P0-4: Separate observed DealPricePnL vs CombinedNonPriceResidual across all 5,742 setups; report undocumented
        per-deal Swap / Commission / Fee explicitly as UNKNOWN.
"""
from __future__ import annotations

import argparse
import re
import sys
from collections import defaultdict
from decimal import Decimal
from pathlib import Path
from typing import Dict, List, Tuple

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts.phase3_1_revalidation.common import (
    CONTRACT_SIZE,
    FILE2_ROOT_DEFAULT,
    OUT_DIR_DEFAULT,
    SETUP_5742_VERIFIED,
    calc_pnl_stats,
    fmt,
    get_journal_path,
    get_run_dir,
    load_verified_5742_setups,
    parse_mt5_dt,
    round_half_up_2,
    verify_mq5_untouched,
    write_csv,
    write_json,
)

# Regex patterns for 20261221.log (UTF-16LE)
RE_ACC_STOP = re.compile(
    r"(\d{4}\.\d{2}\.\d{2} \d{2}:\d{2}:\d{2})\s+ACCOUNT_STOP\|AccountFloating=([-\d.]+)\|Limit=([-\d.]+)"
)
RE_DEAL_DONE = re.compile(
    r"(\d{4}\.\d{2}\.\d{2} \d{2}:\d{2}:\d{2})\s+deal #(\d+) (buy|sell) ([\d.]+) XAUUSD at ([\d.]+) done \(based on order #(\d+)\)"
)
RE_CLOSE_MARKET = re.compile(
    r"(\d{4}\.\d{2}\.\d{2} \d{2}:\d{2}:\d{2})\s+(?:market (?:buy|sell)|take profit triggered|stop out triggered) .*?#(\d+)"
)
RE_POS_CLOSE_LINK = re.compile(
    r"(\d{4}\.\d{2}\.\d{2} \d{2}:\d{2}:\d{2})\s+market (?:buy|sell) [\d.]+ XAUUSD, close #(\d+)"
)
RE_TP_TRIG = re.compile(
    r"(\d{4}\.\d{2}\.\d{2} \d{2}:\d{2}:\d{2})\s+take profit triggered #\d+ (?:buy|sell) [\d.]+ XAUUSD [\d.]+ tp: [\d.]+"
)
RE_TP_TRIG_POS = re.compile(
    r"(\d{4}\.\d{2}\.\d{2} \d{2}:\d{2}:\d{2})\s+take profit triggered #(\d+) (buy|sell) ([\d.]+) XAUUSD ([\d.]+)"
)
RE_SO_TRIG_POS = re.compile(
    r"(\d{4}\.\d{2}\.\d{2} \d{2}:\d{2}:\d{2})\s+position stop out triggered at [\d.]+% \[#(\d+) (buy|sell) ([\d.]+) XAUUSD ([\d.]+)"
)
RE_COMM_LINE = re.compile(r"Commission:\s*([-\d.]+)")
RE_SWAP_WORD = re.compile(r"\bswap\b", re.IGNORECASE)


def parse_journal_forensics(journal_path: Path, setups: List[Dict]) -> Dict:
    """
    Single-pass streaming parse of 20261221.log (UTF-16LE) to extract:
      - All ACCOUNT_STOP log lines (timestamp -> AccountFloating)
      - All PositionID -> open/close deal prices for exact DealPricePnL reconstruction
      - Setup #5742 stop-out lines verbatim
      - Commission/Swap evidence counts across the entire 3.14M-line journal
    """
    # Map PositionID -> (SetupID, StepNo, Direction) from PositionOpenDataset (11,644 legs)
    pos_to_meta: Dict[int, Tuple[int, int, str]] = {}
    for s in setups:
        for st in s["pos_steps"]:
            pid = int(st["PositionID"])
            pos_to_meta[pid] = (s["setup_id"], int(st["StepNo"]), s["direction"])

    # Track open and close deals by PositionID
    # Entry order ticket == PositionID in MT5 Strategy Tester!
    open_deals: Dict[int, Tuple[str, Decimal, Decimal, str]] = {}   # pid -> (side, vol, price, ts)
    close_deals: Dict[int, Tuple[str, Decimal, Decimal, str]] = {}  # pid -> (side, vol, price, ts)
    account_stops: List[Tuple[str, float, int]] = []
    setup_5742_log_lines: List[Dict] = []

    pending_close_pid: int = 0
    commission_lines = 0
    commission_nonzero = 0
    swap_mentions = 0
    total_lines = 0

    with open(journal_path, "r", encoding="utf-16", errors="replace") as fh:
        for ln, raw in enumerate(fh, 1):
            total_lines = ln
            if "ACCOUNT_STOP|" in raw:
                m = RE_ACC_STOP.search(raw)
                if m:
                    account_stops.append((m.group(1), float(m.group(2)), ln))
            if "Commission:" in raw:
                commission_lines += 1
                mc = RE_COMM_LINE.search(raw)
                if mc and abs(float(mc.group(1))) > 1e-9:
                    commission_nonzero += 1
            if "swap" in raw.lower():
                if RE_SWAP_WORD.search(raw):
                    swap_mentions += 1

            # Capture #5742 stop-out block
            if "2025.10.27 11:36:00" in raw or "#40420" in raw or "#40423" in raw:
                if "2025.10.27 11:36:00" in raw:
                    setup_5742_log_lines.append({"line": ln, "text": raw.strip()})

            # Link close events -> next deal # done
            if "close #" in raw:
                m = RE_POS_CLOSE_LINK.search(raw)
                if m:
                    pending_close_pid = int(m.group(2))
                continue
            if "take profit triggered #" in raw:
                m = RE_TP_TRIG_POS.search(raw)
                if m:
                    pending_close_pid = int(m.group(2))
                continue
            if "position stop out triggered" in raw:
                m = RE_SO_TRIG_POS.search(raw)
                if m:
                    pending_close_pid = int(m.group(2))
                continue

            if "deal #" in raw and " done (based on order #" in raw:
                m = RE_DEAL_DONE.search(raw)
                if m:
                    ts, _did, side, vol_s, px_s, ord_s = m.groups()
                    ord_id = int(ord_s)
                    vol = Decimal(vol_s)
                    px = Decimal(px_s)
                    if ord_id in pos_to_meta and ord_id not in open_deals:
                        open_deals[ord_id] = (side, vol, px, ts)
                    elif pending_close_pid in pos_to_meta:
                        close_deals[pending_close_pid] = (side, vol, px, ts)
                        pending_close_pid = 0

    return {
        "total_lines": total_lines,
        "pos_to_meta": pos_to_meta,
        "open_deals": open_deals,
        "close_deals": close_deals,
        "account_stops": account_stops,
        "setup_5742_log_lines": setup_5742_log_lines,
        "commission_lines": commission_lines,
        "commission_nonzero": commission_nonzero,
        "swap_mentions": swap_mentions,
    }


def _verify_mq5_mae_lines(repo_root: Path) -> Dict:
    """Verify exact line numbers in untouched 4bf0b86 MQ5 proving OnTick -> AccountStopCheck before UpdateDrawdown."""
    mq5_path = repo_root / "deliverables" / "FAM_v9_243_phase_2_3_3_exact_pattern_integrity.mq5"
    lines = mq5_path.read_text(encoding="utf-8", errors="replace").splitlines()

    def find_line(needle: str, start: int = 1) -> int:
        for i in range(start, len(lines) + 1):
            if needle in lines[i - 1]:
                return i
        raise RuntimeError(f"Pattern not found in MQ5: {needle}")

    l_ontick = find_line("void OnTick()")
    l_acc_stop_call = find_line("AccountStopCheck();", l_ontick)
    l_manage_call = find_line("ManageSetups();", l_ontick)
    l_manage_def = find_line("void ManageSetups()")
    l_manage_ref_def = find_line("void ManageReferenceSetup(const int idx)")
    l_upd_dd_call = find_line("UpdateDrawdown(idx);", l_manage_ref_def)
    l_upd_dd_def = find_line("void UpdateDrawdown(int idx)")
    l_mae_write = find_line("g_setups[idx].mae_money = -profit;", l_upd_dd_def)
    l_close_setup_def = find_line("void CloseSetupWithReason(int idx, string reason)")
    l_rx_fin_call = find_line("RX_FinalizeSetup(idx, realized", l_close_setup_def)

    # Confirm UpdateDrawdown is called ONLY ONCE in the entire file
    upd_call_lines = [i for i, ln in enumerate(lines, 1) if "UpdateDrawdown(" in ln and "void UpdateDrawdown" not in ln]
    # Confirm CloseSetupWithReason never calls UpdateDrawdown
    close_fn_end = l_upd_dd_def - 1
    close_calls_upd = any("UpdateDrawdown" in lines[i - 1] for i in range(l_close_setup_def, close_fn_end + 1))

    assert l_acc_stop_call < l_manage_call, "Expected AccountStopCheck BEFORE ManageSetups in OnTick!"
    assert upd_call_lines == [l_upd_dd_call], f"Unexpected UpdateDrawdown call sites: {upd_call_lines}"
    assert not close_calls_upd, "CloseSetupWithReason unexpectedly calls UpdateDrawdown!"

    return {
        "OnTick_line": l_ontick,
        "AccountStopCheck_call_line": l_acc_stop_call,
        "ManageSetups_call_line": l_manage_call,
        "ManageSetups_def_line": l_manage_def,
        "ManageReferenceSetup_def_line": l_manage_ref_def,
        "UpdateDrawdown_only_call_line": l_upd_dd_call,
        "UpdateDrawdown_def_line": l_upd_dd_def,
        "mae_money_write_line": l_mae_write,
        "CloseSetupWithReason_def_line": l_close_setup_def,
        "RX_FinalizeSetup_call_line": l_rx_fin_call,
        "UpdateDrawdown_total_call_sites": len(upd_call_lines),
        "CloseSetupWithReason_calls_UpdateDrawdown": close_calls_upd,
    }


def run_p0(file2_root: Path = FILE2_ROOT_DEFAULT, out_dir: Path = OUT_DIR_DEFAULT) -> Dict:
    out_dir.mkdir(parents=True, exist_ok=True)
    mq5_sha = verify_mq5_untouched(ROOT)
    setups = load_verified_5742_setups(file2_root)
    journal_path = get_journal_path(file2_root)
    print(f"[P0] Loaded {len(setups)} verified setups; parsing {journal_path}...")
    jf = parse_journal_forensics(journal_path, setups)
    mq5_proof = _verify_mq5_mae_lines(ROOT)
    print(
        f"[P0] Journal parsed ({jf['total_lines']:,} lines): "
        f"{len(jf['open_deals']):,}/11,644 open deals, {len(jf['close_deals']):,}/11,644 close deals, "
        f"{len(jf['account_stops'])} ACCOUNT_STOP lines."
    )

    # =========================================================================
    # P0-1: Setup #5742 Hard Error Correction & Full Metric Recomputation
    # =========================================================================
    s5742 = next(s for s in setups if s["setup_id"] == 5742)
    # Build exact side-by-side Phase 3 (buggy #5742) vs Phase 3.1 (corrected #5742) metrics
    def cohort_summary(rows: List[Dict]) -> Tuple[int, float, int, float]:
        n = len(rows)
        pnl = round(sum(r["net_pnl"] for r in rows), 2)
        stops = sum(r["y_stop"] for r in rows)
        med_hold = float(np.median([r["hold_min"] for r in rows])) if n else 0.0
        return n, pnl, stops, med_hold

    # Phase 3.1 (Corrected)
    same_day_v = [s for s in setups if s["same_day"] == 1]
    overnight_v = [s for s in setups if s["same_day"] == 0]
    under4h_v = [s for s in setups if s["hold_min"] < 240.0]
    ge4h_v = [s for s in setups if s["hold_min"] >= 240.0]

    # Phase 3 (Buggy #5742: close_time = 2025.12.22 09:05:32 -> overnight, hold = 80,696.53 min)
    same_day_old = [s for s in setups if s["same_day"] == 1 and s["setup_id"] != 5742]
    overnight_old = [s for s in setups if s["same_day"] == 0 or s["setup_id"] == 5742]
    under4h_old = [s for s in setups if s["hold_min"] < 240.0 and s["setup_id"] != 5742]
    ge4h_old = [s for s in setups if s["hold_min"] >= 240.0 or s["setup_id"] == 5742]

    # Strict assertions matching verified ground truth
    assert len(same_day_v) == 5195 and round(sum(s["net_pnl"] for s in same_day_v), 2) == 4613.86
    assert len(overnight_v) == 547 and round(sum(s["net_pnl"] for s in overnight_v), 2) == -14599.94
    assert round(sum(s["net_pnl"] for s in under4h_v), 2) == 13060.46

    p0_1_rows = [
        {
            "Metric": "Setup_5742_CloseTime",
            "Phase3_Buggy_89d696d": "2025.12.22 09:05:32 (tester EOT artifact)",
            "Phase3_1_Verified": s5742["close_time"],
            "Delta_Or_Status": "CORRECTED (-55.9 days; verified in 20261221.log:L3139504..3139516)",
        },
        {
            "Metric": "Setup_5742_HoldDuration_Min",
            "Phase3_Buggy_89d696d": "80696.53",
            "Phase3_1_Verified": fmt(s5742["hold_min"], 2),
            "Delta_Or_Status": "CORRECTED (3h 27m, same-day, <4h)",
        },
        {
            "Metric": "Setup_5742_MFEMoney_USD",
            "Phase3_Buggy_89d696d": "0.00",
            "Phase3_1_Verified": fmt(s5742["mfe_money"], 2),
            "Delta_Or_Status": "+3.00 (preserved from RX_Labels)",
        },
        {
            "Metric": "Setup_5742_MAEMoney_USD",
            "Phase3_Buggy_89d696d": "-242.57 (wrong sign & substituted with Realized)",
            "Phase3_1_Verified": fmt(s5742["mae_money"], 2),
            "Delta_Or_Status": "CORRECTED (+297.63 positive magnitude from RX_Labels; MaxDDMoney=300.63)",
        },
        {
            "Metric": "Setup_5742_RealizedPnL_USD",
            "Phase3_Buggy_89d696d": "-242.57",
            "Phase3_1_Verified": fmt(s5742["net_pnl"], 2),
            "Delta_Or_Status": "UNCHANGED (verified 4 BUY legs stop-out at 17.19% margin)",
        },
        {
            "Metric": "SameDay_Count",
            "Phase3_Buggy_89d696d": str(len(same_day_old)),
            "Phase3_1_Verified": str(len(same_day_v)),
            "Delta_Or_Status": "+1",
        },
        {
            "Metric": "SameDay_NetPnL_USD",
            "Phase3_Buggy_89d696d": fmt(sum(s["net_pnl"] for s in same_day_old), 2),
            "Phase3_1_Verified": fmt(sum(s["net_pnl"] for s in same_day_v), 2),
            "Delta_Or_Status": "-242.57",
        },
        {
            "Metric": "Overnight_Count",
            "Phase3_Buggy_89d696d": str(len(overnight_old)),
            "Phase3_1_Verified": str(len(overnight_v)),
            "Delta_Or_Status": "-1",
        },
        {
            "Metric": "Overnight_NetPnL_USD",
            "Phase3_Buggy_89d696d": fmt(sum(s["net_pnl"] for s in overnight_old), 2),
            "Phase3_1_Verified": fmt(sum(s["net_pnl"] for s in overnight_v), 2),
            "Delta_Or_Status": "+242.57",
        },
        {
            "Metric": "Under4h_Count",
            "Phase3_Buggy_89d696d": str(len(under4h_old)),
            "Phase3_1_Verified": str(len(under4h_v)),
            "Delta_Or_Status": "+1",
        },
        {
            "Metric": "Under4h_NetPnL_USD",
            "Phase3_Buggy_89d696d": fmt(sum(s["net_pnl"] for s in under4h_old), 2),
            "Phase3_1_Verified": fmt(sum(s["net_pnl"] for s in under4h_v), 2),
            "Delta_Or_Status": "-242.57",
        },
        {
            "Metric": "Over4h_Count",
            "Phase3_Buggy_89d696d": str(len(ge4h_old)),
            "Phase3_1_Verified": str(len(ge4h_v)),
            "Delta_Or_Status": "-1",
        },
        {
            "Metric": "Over4h_NetPnL_USD",
            "Phase3_Buggy_89d696d": fmt(sum(s["net_pnl"] for s in ge4h_old), 2),
            "Phase3_1_Verified": fmt(sum(s["net_pnl"] for s in ge4h_v), 2),
            "Delta_Or_Status": "+242.57",
        },
    ]

    # Full corrected hold-duration bucket table
    duration_buckets = [
        ("0_Under_15m", lambda m: m < 15.0),
        ("1_15m_to_60m", lambda m: 15.0 <= m < 60.0),
        ("2_1h_to_4h", lambda m: 60.0 <= m < 240.0),
        ("3_4h_to_24h", lambda m: 240.0 <= m < 1440.0),
        ("4_Over_24h", lambda m: m >= 1440.0),
        ("AGG_Under_4h", lambda m: m < 240.0),
        ("AGG_Over_4h", lambda m: m >= 240.0),
        ("AGG_SameDay", None),
        ("AGG_Overnight", None),
    ]
    hold_rows = []
    for label, pred in duration_buckets:
        if label == "AGG_SameDay":
            sub = same_day_v
        elif label == "AGG_Overnight":
            sub = overnight_v
        else:
            sub = [s for s in setups if pred(s["hold_min"])]
        pnls = np.array([s["net_pnl"] for s in sub], dtype=np.float64)
        net, pf, dd = calc_pnl_stats(pnls)
        stops = sum(s["y_stop"] for s in sub)
        acc_stops = sum(s["y_account_stop"] for s in sub)
        so_stops = sum(s["y_broker_stop_out"] for s in sub)
        s4 = sum(s["y_step4"] for s in sub)
        s5 = sum(s["y_step5"] for s in sub)
        hold_rows.append({
            "Cohort": label,
            "Count": len(sub),
            "SharePct": fmt(100.0 * len(sub) / len(setups), 2),
            "StopsTotal": stops,
            "AccountStops": acc_stops,
            "BrokerStopOuts": so_stops,
            "StopRatePct": fmt(100.0 * stops / len(sub), 2) if sub else "",
            "Step4PlusCount": s4,
            "Step5Count": s5,
            "NetPnL_USD": fmt(net, 2),
            "AvgPnL_USD": fmt(net / len(sub), 2) if sub else "",
            "ProfitFactor": fmt(pf, 3),
            "MaxDD_USD": fmt(dd, 2),
            "MedianHoldMin": fmt(float(np.median([s["hold_min"] for s in sub])), 2) if sub else "",
        })

    write_csv(out_dir / "p0_setup5742_correction_and_recomputation.csv", p0_1_rows)
    write_csv(out_dir / "p0_hold_duration_corrected_5742.csv", hold_rows)

    # =========================================================================
    # P0-2: Root-Cause Forensics of #4097 & ALL 96 Stops (MAE vs Realized)
    # =========================================================================
    acc_stop_by_ts: Dict[str, List[Tuple[float, int]]] = defaultdict(list)
    for ts, flt, ln in jf["account_stops"]:
        acc_stop_by_ts[ts].append((flt, ln))

    stop_setups = [s for s in setups if s["y_stop"] == 1]
    mae_rows = []
    acc_mae_lt_300 = 0
    acc_mae_lt_abs_pnl = 0
    gaps_over_10 = 0
    s4097_detail = {}

    for s in stop_setups:
        sid = s["setup_id"]
        fp = s["net_pnl"]
        mae = s["mae_money"]
        gap = abs(fp) - mae
        if s["stop_subtype"] == "ACCOUNT_STOP":
            if mae < 300.0:
                acc_mae_lt_300 += 1
            if mae < abs(fp) - 0.01:
                acc_mae_lt_abs_pnl += 1
        if gap > 10.0:
            gaps_over_10 += 1

        # Match ACCOUNT_STOP log floating PnL by close timestamp
        log_matches = acc_stop_by_ts.get(s["close_time"], [])
        acc_flt_log = log_matches[0][0] if log_matches else np.nan
        acc_log_line = log_matches[0][1] if log_matches else ""

        # Total open lot size at stop
        tot_lots = sum(0.01 * int(st["StepNo"]) for st in s["pos_steps"])
        implied_px_jump = (gap / (tot_lots * 100.0)) if (tot_lots > 0 and gap > 0) else 0.0

        # Categorize root cause
        if s["stop_subtype"] == "BROKER_STOP_OUT":
            rc = "BROKER_MARGIN_STOP_OUT_BEFORE_300_TRIGGER (MAE=297.63 occurred earlier; liquidated at -242.57)"
        elif gap > 50.0:
            rc = "ONTICK_ORDER_BUG_PLUS_MAJOR_TICK_OR_SESSION_GAP (AccountStopCheck L53373 ran before UpdateDrawdown L48761)"
        elif gap > 10.0:
            rc = "ONTICK_ORDER_BUG_PLUS_MODERATE_TICK_GAP (AccountStopCheck L53373 ran before UpdateDrawdown L48761)"
        else:
            rc = "ONTICK_ORDER_BUG_NORMAL_CROSSING (MAE frozen at t-1 < $300; stop tick skipped UpdateDrawdown)"

        row = {
            "SetupID": sid,
            "Direction": s["direction"],
            "StopSubtype": s["stop_subtype"],
            "MaxStep": s["max_step"],
            "TotalLotsAtStop": fmt(tot_lots, 2),
            "EntryTime": s["entry_time"],
            "CloseTime": s["close_time"],
            "HoldMin": fmt(s["hold_min"], 1),
            "AccountStopLogLine": acc_log_line,
            "AccountFloatingAtTrigger_Log": fmt(acc_flt_log, 2),
            "FinalProfit_USD": fmt(fp, 2),
            "RX_MAEMoney_USD": fmt(mae, 2),
            "RX_MaxDDMoney_USD": fmt(s["max_dd_money"], 2),
            "Gap_AbsFinalPnL_Minus_MAE_USD": fmt(gap, 2),
            "ImpliedSingleJumpPriceMove_USD_oz": fmt(implied_px_jump, 3),
            "MAE_Under_300": "YES" if mae < 300.0 else "NO",
            "RootCauseCategory": rc,
        }
        mae_rows.append(row)

        if sid == 4097:
            # Reconstruct exact basket avg entry for #4097 from journal open deals
            leg_info = []
            w_sum = Decimal("0")
            v_sum = Decimal("0")
            for st in s["pos_steps"]:
                pid = int(st["PositionID"])
                if pid in jf["open_deals"]:
                    _, v, px, ts = jf["open_deals"][pid]
                    w_sum += v * px
                    v_sum += v
                    leg_info.append({"step": int(st["StepNo"]), "pid": pid, "vol": float(v), "open_price": float(px), "open_time": ts})
            avg_px = float(w_sum / v_sum) if v_sum > 0 else np.nan
            exit_px = float(jf["close_deals"][int(s["pos_steps"][0]["PositionID"])][2]) if int(s["pos_steps"][0]["PositionID"]) in jf["close_deals"] else np.nan
            implied_pre_gap_bid = avg_px - (mae / (float(v_sum) * 100.0))
            s4097_detail = {
                "setup_id": 4097,
                "direction": "BUY",
                "legs": leg_info,
                "total_lots": float(v_sum),
                "weighted_avg_entry_price": round(avg_px, 4),
                "rx_mae_money": mae,
                "implied_lowest_bid_before_1600": round(implied_pre_gap_bid, 4),
                "exit_bid_at_1600": round(exit_px, 4),
                "price_jump_usd_oz": round(implied_pre_gap_bid - exit_px, 4),
                "dollar_jump_0_15_lots": round((implied_pre_gap_bid - exit_px) * 15.0, 2),
                "account_floating_log": float(acc_flt_log),
                "final_profit": fp,
                "gap_usd": round(gap, 2),
                "market_context": "2023.03.07 16:00:00 broker time (15:00 UTC / 10:00 AM EST): Fed Chair Powell hawkish Senate testimony headline plunge + sparse 15:00-15:59 tick activity; OnTick called AccountStopCheck (L53373) BEFORE UpdateDrawdown (L48761), freezing MAEMoney at pre-gap -$125.41.",
            }

    assert acc_mae_lt_300 == 95, f"Expected 95/95 ACCOUNT_STOP with MAE < 300, got {acc_mae_lt_300}"
    assert acc_mae_lt_abs_pnl == 95, f"Expected 95/95 ACCOUNT_STOP with MAE < |FinalProfit|, got {acc_mae_lt_abs_pnl}"
    mae_rows.sort(key=lambda r: float(r["Gap_AbsFinalPnL_Minus_MAE_USD"]), reverse=True)
    write_csv(out_dir / "p0_mae_gap_root_cause_96_stops.csv", mae_rows)

    # =========================================================================
    # P0-3: Emergency-Stop "Exact Upper Bound" Correction & Explicit Assumptions
    # =========================================================================
    # Real overshoot distribution on the 95 observed -$300 ACCOUNT_STOP events:
    acc_stops_only = [s for s in setups if s["stop_subtype"] == "ACCOUNT_STOP"]
    overshoots = np.array([abs(s["net_pnl"]) - 300.0 for s in acc_stops_only], dtype=np.float64)
    os_med = float(np.median(overshoots))
    os_mean = float(np.mean(overshoots))
    os_p90 = float(np.percentile(overshoots, 90))
    os_max = float(np.max(overshoots))

    base_net_all = float(sum(s["net_pnl"] for s in setups))
    p0_3_rows = []
    for cap in (100.0, 150.0, 200.0, 250.0, 300.0):
        # 1. Phase 3 naive MAE-only formula (MISCLASSIFIES setups where MAEMoney < cap < |FinalProfit|!)
        naive_trig = [s for s in setups if s["mae_money"] >= cap]
        naive_missed_stops = [s for s in setups if s["mae_money"] < cap and (-s["net_pnl"]) >= cap]
        naive_pnls = np.array(
            [-cap if s["mae_money"] >= cap else s["net_pnl"] for s in setups], dtype=np.float64
        )
        naive_net, naive_pf, naive_dd = calc_pnl_stats(naive_pnls)

        # 2. Corrected Peak-Loss floor: true_peak_loss >= max(MAEMoney, max(0, -FinalProfit))
        #    (Still CANNOT detect non-stop trades whose intra-tick loss exceeded cap on a tick that never ran UpdateDrawdown!)
        def true_floor(s):
            return max(s["mae_money"], max(0.0, -s["net_pnl"]))

        corr_trig = [s for s in setups if true_floor(s) >= cap]
        zero_slip_pnls = np.array(
            [-cap if true_floor(s) >= cap else s["net_pnl"] for s in setups], dtype=np.float64
        )
        med_slip_pnls = np.array(
            [-(cap + os_med) if true_floor(s) >= cap else s["net_pnl"] for s in setups], dtype=np.float64
        )
        mean_slip_pnls = np.array(
            [-(cap + os_mean) if true_floor(s) >= cap else s["net_pnl"] for s in setups], dtype=np.float64
        )
        p90_slip_pnls = np.array(
            [-(cap + os_p90) if true_floor(s) >= cap else s["net_pnl"] for s in setups], dtype=np.float64
        )

        # Note: For actual stops with gap > os_mean, if a gap jumped straight past cap (e.g. #4097 at 16:00),
        # even a cap of $150/$200/$250 could NOT fill better than the gap open price (-$307.06)!
        gap_aware_pnls = []
        for s in setups:
            tf = true_floor(s)
            if tf >= cap:
                # If MAEMoney < cap and it stopped via gap, execution cannot fill better than actual stop price!
                if s["mae_money"] < cap and (-s["net_pnl"]) >= cap:
                    gap_aware_pnls.append(s["net_pnl"])
                else:
                    gap_aware_pnls.append(-(cap + os_mean))
            else:
                gap_aware_pnls.append(s["net_pnl"])
        gap_aware_pnls = np.array(gap_aware_pnls, dtype=np.float64)

        for regime, arr, trig_n, assume_note in [
            (
                "1_NAIVE_MAE_ZERO_SLIPPAGE (Phase3_Buggy_NotUpperBound)",
                naive_pnls,
                len(naive_trig),
                f"Uses raw RX MAEMoney>=Cap with 0 slippage; FALSELY MISSES {len(naive_missed_stops)} stops where MAE<Cap<=|FinalPnL| (e.g. #4097).",
            ),
            (
                "2_CORRECTED_FLOOR_ZERO_SLIPPAGE (Idealized_NoGap_NoPathChange)",
                zero_slip_pnls,
                len(corr_trig),
                "Assumes instant exact fill at -Cap (0 tick/gap slippage, 0 spread widening, no path-dependency on blocked signals).",
            ),
            (
                "3_CORRECTED_FLOOR_MEDIAN_OVERSHOOT",
                med_slip_pnls,
                len(corr_trig),
                f"Assumes fill at -(Cap + median observed -$300 stop overshoot = ${os_med:.2f}); ignores path-dependency & undetected tick spikes.",
            ),
            (
                "4_CORRECTED_FLOOR_MEAN_OVERSHOOT_AND_GAP_AWARE",
                gap_aware_pnls,
                len(corr_trig),
                f"Uses mean stop overshoot (${os_mean:.2f}) for continuous crossings AND actual gap-stop PnL when MAE<Cap<=|FinalPnL|.",
            ),
            (
                "5_STRESS_P90_OVERSHOOT",
                p90_slip_pnls,
                len(corr_trig),
                f"Stress fill at -(Cap + p90 observed overshoot = ${os_p90:.2f}); still non-MT5 arithmetic (path-dependency unmodeled).",
            ),
        ]:
            net, pf, dd = calc_pnl_stats(arr)
            p0_3_rows.append({
                "Cap_USD": fmt(cap, 0),
                "SensitivityRegime": regime,
                "EvaluationType": "ARITHMETIC_SENSITIVITY_NOT_EXACT_UPPER_BOUND_NOT_MT5_BACKTEST",
                "TriggeredSetups": trig_n,
                "MissedStopsInNaiveMAE": len(naive_missed_stops),
                "MissedStopIDs_Sample": ";".join(str(x["setup_id"]) for x in naive_missed_stops[:8]),
                "BaselineNetPnL_USD": fmt(base_net_all, 2),
                "SimulatedNetPnL_USD": fmt(net, 2),
                "DeltaVsBaseline_USD": fmt(net - base_net_all, 2),
                "SimulatedPF": fmt(pf, 3),
                "SimulatedMaxDD_USD": fmt(dd, 2),
                "ExplicitExecutionPriceAssumptions": assume_note,
            })

    write_csv(out_dir / "p0_emergency_stop_assumptions_audit.csv", p0_3_rows)

    # =========================================================================
    # P0-4: Swap vs Commission vs NonPriceResidual Separation (Explicit UNKNOWN)
    # =========================================================================
    # Recompute DealPricePnL for EVERY setup whose legs all matched in 20261221.log!
    per_setup_res = []
    matched_setups = 0
    matched_legs_total = 0
    total_legs_all = sum(len(s["pos_steps"]) for s in setups)

    for s in setups:
        sid = s["setup_id"]
        legs = s["pos_steps"]
        price_pnl_dec = Decimal("0.00")
        all_ok = True
        for st in legs:
            pid = int(st["PositionID"])
            if pid not in jf["open_deals"] or pid not in jf["close_deals"]:
                all_ok = False
                break
            o_side, o_vol, o_px, _ = jf["open_deals"][pid]
            _, c_vol, c_px, _ = jf["close_deals"][pid]
            assert o_vol == c_vol
            if o_side == "buy":
                leg_pnl = (c_px - o_px) * o_vol * CONTRACT_SIZE
            else:
                leg_pnl = (o_px - c_px) * o_vol * CONTRACT_SIZE
            price_pnl_dec += round_half_up_2(leg_pnl)
            matched_legs_total += 1
        if all_ok:
            matched_setups += 1
            realized_dec = Decimal(f"{s['net_pnl']:.2f}")
            residual_dec = realized_dec - price_pnl_dec
            per_setup_res.append({
                "setup_id": sid,
                "direction": s["direction"],
                "same_day": s["same_day"],
                "y_stop": s["y_stop"],
                "stop_subtype": s["stop_subtype"],
                "max_step": s["max_step"],
                "realized": float(realized_dec),
                "deal_price_pnl": float(price_pnl_dec),
                "non_price_residual": float(residual_dec),
                "has_nonzero_residual": 1 if abs(float(residual_dec)) >= 0.01 else 0,
            })

    # Verify 96/96 stops matched
    stops_res = [r for r in per_setup_res if r["y_stop"] == 1]
    assert len(stops_res) == 96, f"Expected 96 matched stops, got {len(stops_res)}"
    stops_price_pnl = round(sum(r["deal_price_pnl"] for r in stops_res), 2)
    stops_realized = round(sum(r["realized"] for r in stops_res), 2)
    stops_residual = round(sum(r["non_price_residual"] for r in stops_res), 2)
    assert stops_price_pnl == -28636.66
    assert stops_realized == -29229.18
    assert stops_residual == -592.52

    # Cohort breakdown (proving indirect overnight/BUY pattern while marking direct Swap & Commission = UNKNOWN!)
    cohorts = [
        ("ALL_MATCHED_SETUPS", per_setup_res),
        ("ALL_96_STOPS", stops_res),
        ("STOPS_SAME_DAY", [r for r in stops_res if r["same_day"] == 1]),
        ("STOPS_OVERNIGHT", [r for r in stops_res if r["same_day"] == 0]),
        ("NONSTOP_LOSERS", [r for r in per_setup_res if r["y_stop"] == 0 and r["realized"] < 0]),
        ("NONSTOP_WINNERS", [r for r in per_setup_res if r["y_stop"] == 0 and r["realized"] >= 0]),
        ("SAME_DAY_BUY", [r for r in per_setup_res if r["same_day"] == 1 and r["direction"] == "BUY"]),
        ("SAME_DAY_SELL", [r for r in per_setup_res if r["same_day"] == 1 and r["direction"] == "SELL"]),
        ("OVERNIGHT_BUY", [r for r in per_setup_res if r["same_day"] == 0 and r["direction"] == "BUY"]),
        ("OVERNIGHT_SELL", [r for r in per_setup_res if r["same_day"] == 0 and r["direction"] == "SELL"]),
    ]
    cohort_rows = []
    for cname, rows in cohorts:
        n = len(rows)
        n_nz = sum(r["has_nonzero_residual"] for r in rows)
        dp = round(sum(r["deal_price_pnl"] for r in rows), 2)
        rl = round(sum(r["realized"] for r in rows), 2)
        rs = round(sum(r["non_price_residual"] for r in rows), 2)
        cohort_rows.append({
            "Cohort": cname,
            "MatchedSetups": n,
            "SetupsWithNonZeroResidual": n_nz,
            "NonZeroResidualSharePct": fmt(100.0 * n_nz / n, 2) if n else "",
            "DealPricePnL_Observed_USD": fmt(dp, 2),
            "RealizedFinalProfit_Observed_USD": fmt(rl, 2),
            "CombinedNonPriceResidual_Observed_USD": fmt(rs, 2),
            "DirectPerDealSwap_USD": "UNKNOWN",
            "DirectPerDealCommission_USD": "UNKNOWN",
            "DirectPerDealFee_USD": "UNKNOWN",
            "EvidenceStatus": (
                "DIRECTLY_OBSERVED_RESIDUAL_ONLY; CalcHistProfit (L17263) sums DEAL_PROFIT+DEAL_SWAP+DEAL_COMMISSION+DEAL_FEE, "
                "but neither CSV exports nor 20261221.log print per-deal Swap/Commission/Fee. "
                "Overnight concentration is correlational evidence consistent with swap, NOT direct accounting decomposition."
            ),
        })

    write_csv(out_dir / "p0_nonprice_residual_by_cohort.csv", cohort_rows)

    audit_evidence_rows = [
        {
            "Component": "DealPricePnL (Price_Close - Price_Open) * Lots * 100",
            "DirectlyDocumentedInFile2": "YES",
            "ExactSource": "20261221.log per-deal open & close prices + PositionOpenDataset (11,644 legs)",
            "ObservedValue_AllMatchedSetups": fmt(sum(r["deal_price_pnl"] for r in per_setup_res), 2),
            "ObservedValue_96Stops": fmt(stops_price_pnl, 2),
            "Classification": "DIRECTLY_VERIFIED",
        },
        {
            "Component": "RealizedFinalProfit (DEAL_PROFIT + DEAL_SWAP + DEAL_COMMISSION + DEAL_FEE)",
            "DirectlyDocumentedInFile2": "YES",
            "ExactSource": "RX_Labels FinalProfit (5,741) + 20261221.log #5742 stop-out (-242.57); MQ5 CalcHistProfit L17263",
            "ObservedValue_AllMatchedSetups": fmt(sum(r["realized"] for r in per_setup_res), 2),
            "ObservedValue_96Stops": fmt(stops_realized, 2),
            "Classification": "DIRECTLY_VERIFIED",
        },
        {
            "Component": "CombinedNonPriceResidual (RealizedFinalProfit - DealPricePnL)",
            "DirectlyDocumentedInFile2": "YES (Residual Sum Only)",
            "ExactSource": "Exact difference RealizedFinalProfit - DealPricePnL across matched setups",
            "ObservedValue_AllMatchedSetups": fmt(sum(r["non_price_residual"] for r in per_setup_res), 2),
            "ObservedValue_96Stops": fmt(stops_residual, 2),
            "Classification": "DIRECTLY_VERIFIED_COMBINED_RESIDUAL",
        },
        {
            "Component": "Per-Deal Swap (DEAL_SWAP)",
            "DirectlyDocumentedInFile2": "NO (0 swap columns in 15 CSVs; 0 per-deal swap lines in 20261221.log)",
            "ExactSource": "ABSENT from File2 exports & journal",
            "ObservedValue_AllMatchedSetups": "UNKNOWN",
            "ObservedValue_96Stops": "UNKNOWN",
            "Classification": "UNKNOWN (do NOT equate CombinedNonPriceResidual 1:1 to Swap without broker/deal statement)",
        },
        {
            "Component": "Per-Deal Commission (DEAL_COMMISSION)",
            "DirectlyDocumentedInFile2": "NO (0 commission columns in 15 CSVs; Commission: 0.00 appears ONLY in 74 account-margin-error lines on 2025.06.16 #5506)",
            "ExactSource": f"20261221.log has {jf['commission_lines']} account-state lines (all {jf['commission_nonzero']} nonzero), 0 per-deal commission lines",
            "ObservedValue_AllMatchedSetups": "UNKNOWN",
            "ObservedValue_96Stops": "UNKNOWN",
            "Classification": "UNKNOWN (0.00 in 2025.06.16 margin-error snapshots is consistent with zero commission on that account, NOT proof for all 11,644 deals)",
        },
        {
            "Component": "Per-Deal Fee (DEAL_FEE)",
            "DirectlyDocumentedInFile2": "NO (0 fee columns in 15 CSVs; 0 per-deal fee lines in 20261221.log)",
            "ExactSource": "ABSENT from File2 exports & journal",
            "ObservedValue_AllMatchedSetups": "UNKNOWN",
            "ObservedValue_96Stops": "UNKNOWN",
            "Classification": "UNKNOWN",
        },
    ]
    write_csv(out_dir / "p0_swap_commission_residual_audit.csv", audit_evidence_rows)

    summary = {
        "mq5_sha256_4bf0b86": mq5_sha,
        "p0_1_setup_5742": {
            "close_time_verified": s5742["close_time"],
            "hold_min_verified": s5742["hold_min"],
            "mfe_money_verified": s5742["mfe_money"],
            "mae_money_verified": s5742["mae_money"],
            "max_dd_money_verified": s5742["max_dd_money"],
            "realized_pnl_verified": s5742["net_pnl"],
            "same_day_count": len(same_day_v),
            "same_day_net_pnl": round(sum(s["net_pnl"] for s in same_day_v), 2),
            "overnight_count": len(overnight_v),
            "overnight_net_pnl": round(sum(s["net_pnl"] for s in overnight_v), 2),
            "under_4h_count": len(under4h_v),
            "under_4h_net_pnl": round(sum(s["net_pnl"] for s in under4h_v), 2),
            "log_lines_matched": len(jf["setup_5742_log_lines"]),
        },
        "p0_2_mae_and_4097": {
            "mq5_code_proof": mq5_proof,
            "account_stops_total": 95,
            "account_stops_mae_lt_300": acc_mae_lt_300,
            "account_stops_mae_lt_abs_pnl": acc_mae_lt_abs_pnl,
            "account_stops_mae_min": round(min(s["mae_money"] for s in acc_stops_only), 2),
            "account_stops_mae_median": round(float(np.median([s["mae_money"] for s in acc_stops_only])), 2),
            "account_stops_mae_max": round(max(s["mae_money"] for s in acc_stops_only), 2),
            "stops_with_gap_over_10_usd": gaps_over_10,
            "setup_4097_reconstruction": s4097_detail,
        },
        "p0_3_emergency_stop_overshoot": {
            "observed_300_stop_overshoot_median_usd": round(os_med, 2),
            "observed_300_stop_overshoot_mean_usd": round(os_mean, 2),
            "observed_300_stop_overshoot_p90_usd": round(os_p90, 2),
            "observed_300_stop_overshoot_max_usd": round(os_max, 2),
            "naive_mae_upper_bound_claim_verdict": "REFUTED_NOT_AN_EXACT_UPPER_BOUND",
        },
        "p0_4_swap_commission_residual": {
            "matched_setups": matched_setups,
            "total_setups": len(setups),
            "matched_legs": matched_legs_total,
            "total_legs": total_legs_all,
            "all_matched_deal_price_pnl": round(sum(r["deal_price_pnl"] for r in per_setup_res), 2),
            "all_matched_realized_pnl": round(sum(r["realized"] for r in per_setup_res), 2),
            "all_matched_combined_residual": round(sum(r["non_price_residual"] for r in per_setup_res), 2),
            "stops_96_deal_price_pnl": stops_price_pnl,
            "stops_96_realized_pnl": stops_realized,
            "stops_96_combined_residual": stops_residual,
            "direct_per_deal_swap": "UNKNOWN",
            "direct_per_deal_commission": "UNKNOWN",
            "direct_per_deal_fee": "UNKNOWN",
            "journal_commission_account_state_lines": jf["commission_lines"],
            "journal_commission_nonzero_lines": jf["commission_nonzero"],
            "journal_swap_word_mentions": jf["swap_mentions"],
        },
    }
    write_json(out_dir / "p0_forensic_summary.json", summary)
    print("[P0] Completed! Summary highlights:")
    print(f"  P0-1 #5742: SameDay={len(same_day_v)} / ${summary['p0_1_setup_5742']['same_day_net_pnl']:+.2f} | Overnight={len(overnight_v)} / ${summary['p0_1_setup_5742']['overnight_net_pnl']:+.2f} | <4h=${summary['p0_1_setup_5742']['under_4h_net_pnl']:+.2f}")
    print(f"  P0-2 #4097: 95/95 ACCOUNT_STOP have MAE < $300 (max=${summary['p0_2_mae_and_4097']['account_stops_mae_max']:.2f}); #4097 gap=${s4097_detail['gap_usd']:.2f} (${s4097_detail['price_jump_usd_oz']:.2f}/oz jump)")
    print(f"  P0-3 Stops: real -$300 overshoot mean=${os_mean:.2f}, med=${os_med:.2f}, p90=${os_p90:.2f}, max=${os_max:.2f}")
    print(f"  P0-4 Costs: matched={matched_setups}/{len(setups)} setups, all_residual=${summary['p0_4_swap_commission_residual']['all_matched_combined_residual']:+.2f}, 96stops_residual=${stops_residual:+.2f}; Swap=UNKNOWN, Comm=UNKNOWN")
    return summary


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--file2-root", type=Path, default=FILE2_ROOT_DEFAULT)
    ap.add_argument("--out-dir", type=Path, default=OUT_DIR_DEFAULT)
    args = ap.parse_args()
    run_p0(args.file2_root, args.out_dir)
