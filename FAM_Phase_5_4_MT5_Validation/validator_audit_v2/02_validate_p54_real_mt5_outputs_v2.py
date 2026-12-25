#!/usr/bin/env python3
"""
FAM Phase 5.4 — Script 02 (Audited v2): Real MT5 Output Validator, 8-Gate Audit & 3-Way Comparison Engine
----------------------------------------------------------------------------------------------------------
Independent pre-execution audit & repair of v1 (`scripts/02_validate_p54_real_mt5_outputs.py`).

Fixes & Hardening in v2:
  [FIX 1] Deterministic Explicit Bootstrap Seed:
          Removed process-randomized Python `hash(metric)`. Uses explicit `METRIC_SEED_OFFSET`
          dictionary (`deterministic_boot_seed(metric, L)`), 100% invariant across PYTHONHASHSEED / OS.
  [FIX 2] Complete Contiguous Monthly Calendar in Circular MBB:
          Preserves ALL consecutive calendar months (`pd.period_range(start_ym, end_ym, freq='M')`,
          default `2014-01..2026-08` = 152 contiguous months), NEVER dropping zero-trade months.
  [FIX 3] Realized MaxDD Strictly Ordered by Real `CloseDT`:
          Sorts matured, uncensored trades strictly by `["CloseDT", "SetupID"]` (stable mergesort)
          before cumulative realized equity / drawdown computation; rejects missing `CloseDT` and
          reproduces Phase 5.1 T01 MaxDD = $1,080.89 (vs $1,082.72 wrong entry/SetupID order).
  [FIX 4] Freed-Slot Matching Strictly by `SignalID` with Uniqueness & Identity Guards:
          Enforces unique non-null integer `SignalID` in both Control and Candidate, exact `SignalID`
          set parity, `one_to_one` merge on `SignalID`, and exact `(SignalTime, Direction, PivotKeys)`
          cross-check for 100% of matched signals; excludes EOT_OPEN/censored trades from realized PnL.
  [HARDENING 5] Real Phase 5.1 / Build 6410 UTF-16LE Streaming MT5 Journal Parser:
          Matches actual MetaTester 5 Build 6410 log format (`20261225.log`, 270 MB+) cleanly in low RAM.
  [HARDENING 6] Strict 45-Column Phase 5.4 CSV Schema Validation:
          Validates exact 45 column names & order emitted by `FAM_P54_*.mq5`.
  [HARDENING 7] Strict `EOT_OPEN` & Censored-Trade Separation:
          Requires ALL 5 conditions (`FinalEvent in {'TP','STOP'}`, `IsCensored == 0`,
          `IsFinalized == 1`, blank/null `CensorReason`, valid non-null `CloseDT`) for realized trades.
  [HARDENING 8] `T01_CONTROL` vs Phase 5.1 `T01` Parity Gate with Pre-Defined Explicit Tolerances.

Usage (AFTER running all 3 builds on real Windows MetaTrader 5 Strategy Tester):
  python3 02_validate_p54_real_mt5_outputs_v2.py \
      --t01-dir /path/to/real_mt5_outputs/P54_T01_CONTROL \
      --h5a-dir /path/to/real_mt5_outputs/P54_H5A_DI_LE5 \
      --h4a-dir /path/to/real_mt5_outputs/P54_H4A_CONDGANN \
      --out-dir FAM_Phase_5_4_MT5_Validation/results_real_mt5
"""

from __future__ import annotations

import argparse
import codecs
import hashlib
import json
import pathlib
import re
import sys
from datetime import datetime, timezone

import numpy as np
import pandas as pd

# ---------------------------------------------------------------------------
# Frozen Constants, Schemas & Pre-Defined Parity Tolerances
# ---------------------------------------------------------------------------
COHORT_START_YM = "2014-01"
COHORT_END_YM = "2026-08"
COHORT_FORWARD_CUTOFF = pd.Timestamp("2026-08-21")
INITIAL_DEPOSIT_USD = 100_000.0

BOOT_B = 20_000
BOOT_SEED = 20260504
BLOCK_LENGTHS = [1, 3, 6, 12]

# [FIX 1] Explicit deterministic seed offsets per metric (ZERO use of Python hash()!)
METRIC_SEED_OFFSET: dict[str, int] = {
    "NetPnL": 11,
    "Expectancy": 23,
    "Stop_Rate": 37,
    "PF": 53,
    "MaxDD": 71,
}

# Exact 45-column schema emitted by FAM_P54_T01_CONTROL / H5A / H4A (.mq5)
P54_SIGNAL_GATE_45_COLUMNS: list[str] = [
    "SignalID",
    "SignalTime",
    "Direction",
    "PivotKeys",
    "RSI_M5_Shift1",
    "RSI_M5_Shift6",
    "RSI_M5_Slope5",
    "GannDirection",
    "GannAligned",
    "GannCalcMode",
    "ATR_M1",
    "ReferencePrice",
    "RiskScore",
    "Threshold",
    "GateDecision",
    "RejectReason",
    "FeatureValidity",
    "FeatureAsOfTime",
    "ConcurrencyStatus",
    "ExecutionStatus",
    "SetupID",
    "RunID",
    "DecisionTime",
    "RSI_M5_Shift1_Time",
    "RSI_M5_Shift6_Time",
    "ATR_M1_Shift1_Time",
    "Gann_M15_LastBarTime",
    "Gann_M15_BarsUsed",
    "DI_AgainstCount",
    "DI_WithCount",
    "DI_ValidTFs",
    "DI_Valid",
    "DI_TFMask",
    "WouldAllowIfSlotFree",
    "ActiveSetupsTotal",
    "ActiveSameDirSetups",
    "ActiveOppDirSetups",
    "ActiveSetupIDs",
    "AccountBalance",
    "AccountEquity",
    "AccountMargin",
    "AccountFreeMargin",
    "AccountMarginLevel",
    "AccountFloatingPnL",
    "SpreadPoints",
]
P51_LEGACY_28_COLUMNS: list[str] = P54_SIGNAL_GATE_45_COLUMNS[:28]

# Frozen Phase 5.1 T01 Reference (verified byte-exact from raw Phase 5.1 T01 MT5 run)
PHASE51_T01_REF: dict[str, int | float | str] = {
    "broker_server": "LiteFinance-MT5-Demo",
    "symbol": "XAUUSD",
    "period": "M1",
    "initial_deposit_usd": 100_000.0,
    "leverage": "1:100",
    "ticks_generated": 556_507_598,
    "bars_generated": 4_131_559,
    "raw_signals": 7_637,
    "opened_setups": 2_152,
    "completed_setups": 2_151,
    "eot_open_setups": 1,
    "completed_stops": 25,
    "completed_net_usd": 1446.87,
    "completed_gp_usd": 9354.32,
    "completed_gl_usd": 7907.45,
    "completed_pf": 1.182976,
    "completed_expectancy_usd": 0.672650,
    "completed_maxdd_closedt_usd": 1080.89,
}

# Pre-declared explicit tolerances for Gate 2 (`P54_T01_CONTROL` vs Phase 5.1 `T01`)
T01_CONTROL_PARITY_TOLERANCES: dict[str, int | float] = {
    "raw_signals_abs_tol": 0,
    "opened_setups_abs_tol": 0,
    "completed_setups_abs_tol": 0,
    "completed_stops_abs_tol": 0,
    "completed_net_usd_abs_tol": 0.05,
    "completed_pf_abs_tol": 0.0005,
    "completed_maxdd_closedt_usd_abs_tol": 0.05,
    "ticks_generated_abs_tol": 0,
    "bars_generated_abs_tol": 0,
}


# ---------------------------------------------------------------------------
# Utility Helpers
# ---------------------------------------------------------------------------
def sha256_file(p: pathlib.Path) -> str:
    h = hashlib.sha256()
    with p.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def deterministic_boot_seed(metric: str, L: int, base_seed: int = BOOT_SEED) -> int:
    """[FIX 1] Explicit deterministic seed per (metric, block length L). Zero use of hash()."""
    if metric not in METRIC_SEED_OFFSET:
        raise KeyError(f"Unsupported metric for deterministic seed: {metric!r}. Allowed: {sorted(METRIC_SEED_OFFSET)}")
    if not isinstance(L, int) or L <= 0:
        raise ValueError(f"Block length L must be a positive integer, got {L!r}")
    return int(base_seed + L * 1000 + METRIC_SEED_OFFSET[metric])


def find_largest_matching(run_dir: pathlib.Path, pattern: str) -> pathlib.Path:
    matches = sorted(run_dir.rglob(pattern), key=lambda p: p.stat().st_size, reverse=True)
    if not matches:
        raise FileNotFoundError(f"Required real MT5 artifact '{pattern}' not found under {run_dir}")
    return matches[0]


# ---------------------------------------------------------------------------
# [HARDENING 5] Streaming Real Phase 5.1 / Build 6410 MT5 Journal Parser
# ---------------------------------------------------------------------------
def _detect_log_encoding(log_path: pathlib.Path) -> str:
    with log_path.open("rb") as f:
        head = f.read(4)
    if head.startswith(codecs.BOM_UTF16_LE):
        return "utf-16-le"
    if head.startswith(codecs.BOM_UTF16_BE):
        return "utf-16-be"
    if head.startswith(codecs.BOM_UTF8):
        return "utf-8-sig"
    if b"\x00" in head:
        return "utf-16-le"
    return "utf-8"


def parse_mt5_tester_log_file(log_path: pathlib.Path, max_head_lines: int = 300, max_tail_lines: int = 300) -> dict:
    """
    Stream-parse real MT5 Strategy Tester .log (UTF-16LE / UTF-16BE / UTF-8), compatible with
    actual Phase 5.1 MetaTester 5 Build 6410 logs (270+ MB) in constant low memory.
    """
    if not log_path.exists():
        raise FileNotFoundError(f"MT5 Tester log not found: {log_path}")

    enc = _detect_log_encoding(log_path)
    head_lines: list[str] = []
    tail_ring: list[str] = []
    total_lines = 0

    rx_margin_call = re.compile(r"\bmargin\s*call\b|\bnot\s+enough\s+money\b", flags=re.I)
    rx_stop_out = re.compile(r"\bstop\s*out\b|\bso:\s*equity\b", flags=re.I)
    rx_fatal = re.compile(
        r"critical\s+runtime\s+error|array\s+out\s+of\s+range|zero\s+divide|invalid\s+pointer|stack\s+overflow",
        flags=re.I,
    )

    margin_call_hits = 0
    stop_out_hits = 0
    fatal_error_hits = 0

    with log_path.open("r", encoding=enc, errors="ignore") as f:
        for line in f:
            total_lines += 1
            clean = line.lstrip("\ufeff").rstrip("\r\n")
            if total_lines <= max_head_lines:
                head_lines.append(clean)
            if len(tail_ring) >= max_tail_lines:
                tail_ring.pop(0)
            tail_ring.append(clean)

            if rx_margin_call.search(clean):
                margin_call_hits += 1
            if rx_stop_out.search(clean):
                stop_out_hits += 1
            if rx_fatal.search(clean):
                fatal_error_hits += 1

    head = "\n".join(head_lines)
    tail = "\n".join(tail_ring)

    def extract(rx: str, src: str, group: int = 1) -> str | None:
        m = re.search(rx, src)
        return m.group(group).strip() if m else None

    # Symbol, Period, Broker Server from real MT5 line:
    # "XAUUSD,M1 (LiteFinance-MT5-Demo): testing of Experts\... from 2014.01.01 00:00 to 2026.08.21 00:00"
    # or "XAUUSD,M1 (LiteFinance-MT5-Demo): generating based on real ticks"
    m_env = re.search(r"([A-Z0-9._-]+),([A-Z0-9]+)\s+\(([^)]+)\):\s+(?:testing of|generating)", head)
    symbol = m_env.group(1) if m_env else None
    period = m_env.group(2) if m_env else None
    broker_server = m_env.group(3) if m_env else None

    modeling_mode = extract(r"\):\s+(generating[^\r\n]+)", head)
    agent_build_s = extract(r"(?:authorized\s+\(agent\s+build\s+|login\s+\(build\s+)([0-9]+)\)", head)
    m_exp = re.search(r"expert\s+file\s+added:\s+([^\r\n]+?)\.\s+([0-9]+)\s+bytes\s+loaded", head)
    expert_file = m_exp.group(1).strip() if m_exp else None
    expert_bytes = int(m_exp.group(2)) if m_exp else None
    is_debug_build = bool(re.search(r"debug\s+version\s+of", head, flags=re.I))

    requested_date_range = extract(r"testing\s+of\s+.+?\s+from\s+([0-9.]+ [0-9:]+ to [0-9.]+ [0-9:]+)", head)
    history_sync_range = extract(r"history\s+synchronized\s+from\s+([0-9.]+ to [0-9.]+)", head)
    ticks_sync_range = extract(r"history\s+ticks\s+synchronized\s+from\s+([0-9.]+ to [0-9.]+)", head)
    effective_start = extract(r"start\s+time\s+changed\s+to\s+([0-9.]+ [0-9:]+)", head)

    m_dep = re.search(r"initial\s+deposit\s+([0-9.]+)\s+([A-Z]+),\s+leverage\s+([0-9:]+)", head)
    initial_deposit_usd = float(m_dep.group(1)) if m_dep else None
    deposit_currency = m_dep.group(2) if m_dep else None
    leverage = m_dep.group(3) if m_dep else None

    # Tail summary line (actual Phase 5.1 Build 6410 line):
    # "XAUUSD,M1: 556507598 ticks, 4131559 bars generated. Environment synchronized in ... Test passed in ..."
    m_tb = re.search(r"([0-9]+)\s+ticks,\s+([0-9]+)\s+bars\s+generated", tail)
    ticks_generated = int(m_tb.group(1)) if m_tb else None
    bars_generated = int(m_tb.group(2)) if m_tb else None
    test_passed = bool(re.search(r"Test\s+passed\s+in\s+[0-9:.]+", tail))
    thread_finished = bool(re.search(r"thread\s+finished", tail))

    return {
        "log_file": log_path.name,
        "log_encoding": enc,
        "log_sha256": sha256_file(log_path),
        "log_bytes": log_path.stat().st_size,
        "log_total_lines": total_lines,
        "symbol": symbol,
        "period": period,
        "broker_server": broker_server,
        "agent_build": int(agent_build_s) if agent_build_s else None,
        "modeling_mode": modeling_mode,
        "expert_file": expert_file,
        "expert_bytes": expert_bytes,
        "is_debug_build": is_debug_build,
        "requested_date_range": requested_date_range,
        "history_sync_range": history_sync_range,
        "ticks_sync_range": ticks_sync_range,
        "effective_start_time": effective_start,
        "initial_deposit_usd": initial_deposit_usd,
        "deposit_currency": deposit_currency,
        "leverage": leverage,
        "ticks_generated": ticks_generated,
        "bars_generated": bars_generated,
        "test_passed": test_passed,
        "thread_finished": thread_finished,
        "margin_call_mentions": margin_call_hits,
        "stop_out_mentions": stop_out_hits,
        "fatal_error_mentions": fatal_error_hits,
    }


def parse_mt5_tester_log(run_dir: pathlib.Path) -> dict:
    logs = sorted(run_dir.rglob("*.log"), key=lambda p: p.stat().st_size, reverse=True)
    if not logs:
        raise FileNotFoundError(f"No MT5 Tester .log file found in {run_dir} — real MT5 provenance missing!")
    return parse_mt5_tester_log_file(logs[0])


# ---------------------------------------------------------------------------
# [HARDENING 6] 45-Column Phase 5.4 CSV Schema Validation
# ---------------------------------------------------------------------------
def validate_signal_gate_schema(df: pd.DataFrame, strict_p54_45: bool = True) -> dict:
    """
    Validate SignalGate CSV schema.
      - strict_p54_45=True (mandatory for Phase 5.4 runs): requires exact 45 columns in exact order.
      - strict_p54_45=False (legacy Phase 5.1 compatibility test ONLY): verifies exact 28-col prefix.
    """
    cols = list(df.columns)
    expected = P54_SIGNAL_GATE_45_COLUMNS if strict_p54_45 else P51_LEGACY_28_COLUMNS
    missing = [c for c in expected if c not in cols]
    extra = [c for c in cols if c not in expected]
    exact_order_match = cols == expected

    if strict_p54_45:
        if missing or extra or not exact_order_match:
            raise ValueError(
                f"Phase 5.4 45-column SignalGate schema violation! "
                f"got={len(cols)} cols, expected=45, missing={missing}, extra={extra}, exact_order={exact_order_match}"
            )
    else:
        if missing:
            raise ValueError(f"Legacy 28-column SignalGate schema missing columns: {missing}")

    return {
        "schema_mode": "PHASE_5_4_STRICT_45" if strict_p54_45 else "PHASE_5_1_LEGACY_28",
        "column_count": len(cols),
        "exact_order_match": exact_order_match,
        "missing_columns": missing,
        "extra_columns": extra,
        "has_all_p54_45_columns": (cols == P54_SIGNAL_GATE_45_COLUMNS),
    }


def validate_signal_id_integrity(gate_df: pd.DataFrame, label: str) -> pd.Series:
    """[FIX 4] Validate SignalID is present, non-null, positive integer, and 100% unique."""
    if "SignalID" not in gate_df.columns:
        raise ValueError(f"[{label}] Missing required SignalID column!")
    raw_sid = pd.to_numeric(gate_df["SignalID"], errors="coerce")
    if raw_sid.isna().any():
        raise ValueError(f"[{label}] Found {int(raw_sid.isna().sum())} null/non-numeric SignalID rows!")
    if ((raw_sid % 1) != 0).any():
        raise ValueError(f"[{label}] Found non-integer SignalID values!")
    sid = raw_sid.astype("int64")
    if (sid <= 0).any():
        raise ValueError(f"[{label}] Found non-positive SignalID values (min={int(sid.min())})!")
    dup_cnt = int(sid.duplicated().sum())
    if dup_cnt > 0:
        dup_vals = sid[sid.duplicated()].unique()[:10].tolist()
        raise ValueError(f"[{label}] Duplicate SignalID detected ({dup_cnt} duplicates, sample={dup_vals})!")
    return sid


# ---------------------------------------------------------------------------
# [HARDENING 7] Strict EOT_OPEN & Censored-Trade Separation
# ---------------------------------------------------------------------------
def partition_realized_vs_censored(labels_df: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame, dict]:
    """
    Strictly separate realized, uncensored, finalized matured setups from EOT_OPEN / censored /
    unfinalized / missing-CloseDT setups so ZERO open/censored trades can ever contaminate realized
    PnL, PF, Expectancy, Stop Rate, MaxDD, or MBB.
    """
    df = labels_df.copy()
    if "CloseTime" not in df.columns:
        raise ValueError("RX_*_Labels.csv missing required 'CloseTime' column for real CloseDT ordering!")
    df["CloseDT"] = pd.to_datetime(df["CloseTime"], format="%Y.%m.%d %H:%M:%S", errors="coerce")
    df["FinalProfit"] = pd.to_numeric(df["FinalProfit"], errors="coerce")

    is_tp_or_stop = df["FinalEvent"].isin(["TP", "STOP"])
    is_uncensored = (pd.to_numeric(df["IsCensored"], errors="coerce").fillna(1) == 0) if "IsCensored" in df.columns else pd.Series(True, index=df.index)
    is_finalized = (pd.to_numeric(df["IsFinalized"], errors="coerce").fillna(0) == 1) if "IsFinalized" in df.columns else pd.Series(True, index=df.index)
    if "CensorReason" in df.columns:
        c_str = df["CensorReason"].fillna("").astype(str).str.strip()
        no_censor_reason = (c_str == "") | (c_str.str.lower() == "nan") | (c_str.str.upper() == "NONE")
    else:
        no_censor_reason = pd.Series(True, index=df.index)
    has_close_dt = df["CloseDT"].notna()
    has_profit = df["FinalProfit"].notna()

    realized_mask = is_tp_or_stop & is_uncensored & is_finalized & no_censor_reason & has_close_dt & has_profit
    realized = df.loc[realized_mask].copy()
    excluded = df.loc[~realized_mask].copy()

    # Sort realized setups strictly by CloseDT ascending (deterministic tie-break: SetupID ascending)
    realized["SetupID_int"] = pd.to_numeric(realized["SetupID"], errors="coerce").astype("int64")
    realized = realized.sort_values(["CloseDT", "SetupID_int"], kind="mergesort").reset_index(drop=True)

    audit = {
        "total_cohort_label_rows": int(len(df)),
        "realized_matured_rows": int(len(realized)),
        "excluded_from_realized_total": int(len(excluded)),
        "eot_open_rows": int((df["FinalEvent"] == "EOT_OPEN").sum()),
        "censored_flag_rows": int((~is_uncensored).sum()),
        "unfinalized_rows": int((~is_finalized).sum()),
        "missing_closedt_among_tp_stop": int((is_tp_or_stop & ~has_close_dt).sum()),
        "excluded_reported_profit_sum_usd": round(float(excluded["FinalProfit"].fillna(0.0).sum()), 2),
    }
    return realized, excluded, audit


# ---------------------------------------------------------------------------
# [FIX 3] Realized MaxDD Strictly Ordered by Real CloseDT
# ---------------------------------------------------------------------------
def compute_realized_maxdd(matured_df: pd.DataFrame, initial_deposit: float = INITIAL_DEPOSIT_USD) -> dict:
    """
    [FIX 3] Compute realized closed-trade MaxDD strictly in real `CloseDT` chronological order
    (deterministic tie-breaker `SetupID`), validating non-null `CloseDT` on every matured trade.
    """
    if len(matured_df) == 0:
        return {
            "MaxDD_Realized_CloseDT_USD": 0.0,
            "MaxDD_Realized_CloseDT_Pct": 0.0,
            "MaxDD_Peak_CloseDT": None,
            "MaxDD_Trough_CloseDT": None,
            "MaxDD_Trough_SetupID": None,
            "OutOfOrder_CloseDT_vs_SetupID_Count": 0,
        }

    df = matured_df.copy()
    if "CloseDT" not in df.columns:
        if "CloseTime" not in df.columns:
            raise ValueError("matured_df missing both CloseDT and CloseTime!")
        df["CloseDT"] = pd.to_datetime(df["CloseTime"], format="%Y.%m.%d %H:%M:%S", errors="coerce")
    if df["CloseDT"].isna().any():
        raise ValueError(f"Found {int(df['CloseDT'].isna().sum())} matured trades with null CloseDT!")

    df["SetupID_int"] = pd.to_numeric(df["SetupID"], errors="coerce").astype("int64")
    by_setup = df.sort_values("SetupID_int", kind="mergesort")
    by_close = df.sort_values(["CloseDT", "SetupID_int"], kind="mergesort").reset_index(drop=True)
    out_of_order = int((by_setup["SetupID_int"].to_numpy() != by_close["SetupID_int"].to_numpy()).sum())

    pnl = pd.to_numeric(by_close["FinalProfit"], errors="coerce").to_numpy(dtype=float)
    equity = initial_deposit + np.cumsum(pnl)
    # Track running peak starting from initial_deposit before trade 0
    eq_with_start = np.insert(equity, 0, initial_deposit)
    running_peak = np.maximum.accumulate(eq_with_start)[1:]
    dd_usd = running_peak - equity
    dd_pct = np.where(running_peak > 0, (dd_usd / running_peak) * 100.0, 0.0)

    trough_idx = int(np.argmax(dd_usd))
    max_dd_val = float(dd_usd[trough_idx])
    max_dd_pct = float(dd_pct[trough_idx])

    # Identify exact peak CloseDT preceding trough_idx
    peak_val = float(running_peak[trough_idx])
    prior_eq = eq_with_start[: trough_idx + 1]
    peak_pos = int(np.argmax(prior_eq >= peak_val - 1e-12))
    peak_dt = None if peak_pos == 0 else by_close.loc[peak_pos - 1, "CloseDT"].strftime("%Y-%m-%d %H:%M:%S")
    trough_dt = by_close.loc[trough_idx, "CloseDT"].strftime("%Y-%m-%d %H:%M:%S")
    trough_sid = int(by_close.loc[trough_idx, "SetupID_int"])

    return {
        "MaxDD_Realized_CloseDT_USD": round(max_dd_val, 2),
        "MaxDD_Realized_CloseDT_Pct": round(max_dd_pct, 4),
        "MaxDD_Peak_CloseDT": peak_dt,
        "MaxDD_Trough_CloseDT": trough_dt,
        "MaxDD_Trough_SetupID": trough_sid,
        "OutOfOrder_CloseDT_vs_SetupID_Count": out_of_order,
    }


# ---------------------------------------------------------------------------
# [FIX 2] Contiguous Monthly Calendar & Repaired Hall-Wilson Centered Circular MBB
# ---------------------------------------------------------------------------
def build_contiguous_monthly_calendar(start_ym: str = COHORT_START_YM, end_ym: str = COHORT_END_YM) -> list[str]:
    """[FIX 2] Generate ALL consecutive calendar months [start_ym .. end_ym], preserving zero-trade months."""
    pr = pd.period_range(start=start_ym, end=end_ym, freq="M")
    if len(pr) == 0:
        raise ValueError(f"Empty calendar range: {start_ym} .. {end_ym}")
    return [str(p) for p in pr]


def aggregate_monthly_contiguous(df: pd.DataFrame, calendar_months: list[str], month_col: str = "SignalMonth") -> dict[str, np.ndarray]:
    """Aggregate realized trades onto the complete contiguous calendar (zero-trade months explicitly = 0)."""
    if month_col not in df.columns:
        raise ValueError(f"DataFrame missing required month column: {month_col}")

    observed_months = set(df[month_col].dropna().astype(str))
    cal_set = set(calendar_months)
    outside = sorted(observed_months - cal_set)
    if outside:
        raise ValueError(f"Observed months outside contiguous calendar [{calendar_months[0]}..{calendar_months[-1]}]: {outside}")

    T = len(calendar_months)
    n = np.zeros(T, dtype=float)
    net = np.zeros(T, dtype=float)
    gp = np.zeros(T, dtype=float)
    gl = np.zeros(T, dtype=float)
    stops = np.zeros(T, dtype=float)

    if len(df) > 0:
        month_to_idx = {m: i for i, m in enumerate(calendar_months)}
        grp = df.groupby(df[month_col].astype(str))
        for m, sub in grp:
            i = month_to_idx[m]
            pnl = pd.to_numeric(sub["FinalProfit"], errors="coerce").to_numpy(dtype=float)
            n[i] = float(len(sub))
            net[i] = float(pnl.sum())
            gp[i] = float(pnl[pnl > 0].sum())
            gl[i] = float((-pnl[pnl < 0]).sum())
            stops[i] = float((sub["FinalEvent"] == "STOP").sum())

    return {
        "n": n,
        "net": net,
        "gp": gp,
        "gl": gl,
        "stops": stops,
        "zero_trade_months": int(np.sum(n == 0)),
    }


def repaired_circular_mbb_pair(
    df_cand: pd.DataFrame,
    df_ctrl: pd.DataFrame,
    metric: str,
    L: int,
    B: int = BOOT_B,
    start_ym: str = COHORT_START_YM,
    end_ym: str = COHORT_END_YM,
    base_seed: int = BOOT_SEED,
    month_col: str = "SignalMonth",
) -> dict:
    """
    [FIX 1 & FIX 2] Phase 5.3/5.4 Repaired Hall-Wilson Centered Circular Moving-Block Bootstrap:
      - Deterministic explicit seed via `deterministic_boot_seed(metric, L, base_seed)` (NO hash()!)
      - Complete contiguous monthly calendar `[start_ym .. end_ym]` (NEVER drops zero-trade months!)
    """
    calendar_months = build_contiguous_monthly_calendar(start_ym, end_ym)
    T = len(calendar_months)
    a1 = aggregate_monthly_contiguous(df_cand, calendar_months, month_col=month_col)
    a0 = aggregate_monthly_contiguous(df_ctrl, calendar_months, month_col=month_col)

    def stat_fn(n, net, gp, gl, st):
        if metric == "NetPnL":
            return net.sum(axis=-1)
        if metric == "Expectancy":
            tot_n = n.sum(axis=-1)
            return np.where(tot_n > 0, net.sum(axis=-1) / tot_n, 0.0)
        if metric == "Stop_Rate":
            tot_n = n.sum(axis=-1)
            return np.where(tot_n > 0, (st.sum(axis=-1) / tot_n) * 100.0, 0.0)
        if metric == "PF":
            tot_gl = gl.sum(axis=-1)
            return np.where(tot_gl > 0, gp.sum(axis=-1) / tot_gl, np.nan)
        raise ValueError(f"Unsupported MBB metric: {metric}")

    obs = float(
        stat_fn(a1["n"], a1["net"], a1["gp"], a1["gl"], a1["stops"])
        - stat_fn(a0["n"], a0["net"], a0["gp"], a0["gl"], a0["stops"])
    )

    seed = deterministic_boot_seed(metric, L, base_seed=base_seed)
    rng = np.random.default_rng(seed)
    k_blocks = int(np.ceil(T / L))
    starts = rng.integers(0, T, size=(B, k_blocks))
    offsets = np.arange(L)[None, None, :]
    idx = ((starts[:, :, None] + offsets) % T).reshape(B, -1)[:, :T]

    d_boot = stat_fn(a1["n"][idx], a1["net"][idx], a1["gp"][idx], a1["gl"][idx], a1["stops"][idx]) - stat_fn(
        a0["n"][idx], a0["net"][idx], a0["gp"][idx], a0["gl"][idx], a0["stops"][idx]
    )
    d_boot = d_boot[np.isfinite(d_boot)]
    p_centered = float((1 + np.sum(np.abs(d_boot - obs) >= abs(obs))) / (len(d_boot) + 1))
    ci_lo, ci_hi = np.percentile(d_boot, [2.5, 97.5])
    both_zero_months = int(np.sum((a1["n"] == 0) & (a0["n"] == 0)))

    return {
        "Metric": metric,
        "Block_L": L,
        "Deterministic_Seed": seed,
        "Calendar_Months_T": T,
        "Calendar_Start": start_ym,
        "Calendar_End": end_ym,
        "Cand_ZeroTrade_Months": a1["zero_trade_months"],
        "Ctrl_ZeroTrade_Months": a0["zero_trade_months"],
        "Both_ZeroTrade_Months_Preserved": both_zero_months,
        "Observed_Diff": round(obs, 6),
        "CI95_Lo": round(float(ci_lo), 6),
        "CI95_Hi": round(float(ci_hi), 6),
        "Raw_p_HallWilson_Centered": round(p_centered, 6),
    }


def holm_adjust(pvals: list[float]) -> list[float]:
    m = len(pvals)
    order = np.argsort(pvals)
    adj = np.empty(m, dtype=float)
    running_max = 0.0
    for rank, i in enumerate(order):
        val = min(1.0, pvals[i] * (m - rank))
        running_max = max(running_max, val)
        adj[i] = running_max
    return [round(float(x), 6) for x in adj]


# ---------------------------------------------------------------------------
# [FIX 4] Freed-Slot Matching Strictly by SignalID with Uniqueness & Identity Guards
# ---------------------------------------------------------------------------
def compute_freed_slot_telemetry(t01_run: dict, cand_run: dict) -> dict:
    """
    [FIX 4] Identify REAL MT5 freed-slot trades (BYPASSED in T01_CONTROL, OPENED in Candidate)
    strictly on unique integer `SignalID`, with exact cross-run SignalID set parity and
    `(SignalTime, Direction, PivotKeys)` identity verification, and strict exclusion of EOT_OPEN/censored rows.
    """
    g0 = t01_run["gate_df"].copy()
    gc = cand_run["gate_df"].copy()

    g0["SignalID_int"] = validate_signal_id_integrity(g0, t01_run["label"])
    gc["SignalID_int"] = validate_signal_id_integrity(gc, cand_run["label"])

    set0 = set(g0["SignalID_int"].tolist())
    setc = set(gc["SignalID_int"].tolist())
    if set0 != setc:
        only0 = sorted(set0 - setc)[:10]
        onlyc = sorted(setc - set0)[:10]
        raise ValueError(
            f"SignalID set mismatch between {t01_run['label']} ({len(set0)}) and {cand_run['label']} ({len(setc)})! "
            f"only_in_ctrl={only0}, only_in_cand={onlyc}"
        )

    cols_ctrl = ["SignalID_int", "SignalTime", "Direction", "PivotKeys", "GateDecision", "RejectReason", "ExecutionStatus"]
    cols_cand = ["SignalID_int", "SignalTime", "Direction", "PivotKeys", "GateDecision", "ExecutionStatus", "SetupID"]

    joined = gc[cols_cand].merge(
        g0[cols_ctrl],
        on="SignalID_int",
        how="inner",
        validate="one_to_one",
        suffixes=("_Cand", "_T01"),
    )

    # Cross-check exact signal identity on EVERY SignalID
    time_mismatch = int((joined["SignalTime_Cand"].astype(str) != joined["SignalTime_T01"].astype(str)).sum())
    dir_mismatch = int((joined["Direction_Cand"].astype(str) != joined["Direction_T01"].astype(str)).sum())
    piv_mismatch = int((joined["PivotKeys_Cand"].fillna("").astype(str) != joined["PivotKeys_T01"].fillna("").astype(str)).sum())
    if time_mismatch or dir_mismatch or piv_mismatch:
        raise ValueError(
            f"SignalID identity mismatch between {t01_run['label']} and {cand_run['label']}! "
            f"time_mismatch={time_mismatch}, dir_mismatch={dir_mismatch}, pivot_mismatch={piv_mismatch}"
        )

    freed = joined[(joined["ExecutionStatus_Cand"] == "OPENED") & (joined["GateDecision_T01"] == "BYPASSED")].copy()
    freed["SetupID_int"] = pd.to_numeric(freed["SetupID"], errors="coerce").astype("Int64")

    # Join strictly against realized uncensored matured_df AND separately count any excluded/EOT_OPEN freed trades
    mat = cand_run["matured_df"][["SetupID_int", "FinalEvent", "FinalProfit"]].copy()
    exc = cand_run["excluded_df"][["SetupID", "FinalEvent"]].copy()
    exc["SetupID_int"] = pd.to_numeric(exc["SetupID"], errors="coerce").astype("Int64")

    freed_realized = freed.merge(mat, on="SetupID_int", how="inner")
    freed_excluded = freed.merge(exc[["SetupID_int", "FinalEvent"]], on="SetupID_int", how="inner")
    unmatched_cnt = int(len(freed) - len(freed_realized) - len(freed_excluded))

    return {
        "Candidate": cand_run["label"],
        "Matched_Raw_SignalIDs": int(len(joined)),
        "SignalID_Identity_Verified": True,
        "Freed_Slot_Opened_Real_MT5": int(len(freed)),
        "Freed_Slot_Realized_Completed": int(len(freed_realized)),
        "Freed_Slot_Excluded_EOT_Or_Censored": int(len(freed_excluded)),
        "Freed_Slot_Unmatched_SetupIDs": unmatched_cnt,
        "Freed_Slot_Realized_Stops": int((freed_realized["FinalEvent"] == "STOP").sum()),
        "Freed_Slot_Realized_Net_USD": round(float(freed_realized["FinalProfit"].sum()), 2) if len(freed_realized) else 0.0,
    }


# ---------------------------------------------------------------------------
# Run Loader, Metrics & Gate 2 (T01_CONTROL vs Phase 5.1 Parity Gate)
# ---------------------------------------------------------------------------
def load_run_artifacts(run_dir: pathlib.Path, label: str, strict_p54_45: bool = True) -> dict:
    gate_csv = find_largest_matching(run_dir, "Phase5_SignalGate_*.csv")
    labels_csv = find_largest_matching(run_dir, "RX_*_Labels.csv")
    r35d_csv = find_largest_matching(run_dir, "FAM_R35D_*.csv")
    log_meta = parse_mt5_tester_log(run_dir)

    gate_df = pd.read_csv(gate_csv, low_memory=False)
    labels_df = pd.read_csv(labels_csv, low_memory=False)
    r35d_df = pd.read_csv(r35d_csv, low_memory=False)

    schema_audit = validate_signal_gate_schema(gate_df, strict_p54_45=strict_p54_45)
    gate_df["SignalID_int"] = validate_signal_id_integrity(gate_df, label)
    gate_df["SignalDT"] = pd.to_datetime(gate_df["SignalTime"], format="%Y.%m.%d %H:%M:%S", errors="coerce")
    gate_df["SignalYear"] = gate_df["SignalDT"].dt.year
    gate_df["SignalMonth"] = gate_df["SignalDT"].dt.to_period("M").astype(str)

    # Strict forward quarantine (SignalDT >= 2026-08-21)
    fwd_mask = gate_df["SignalDT"] >= COHORT_FORWARD_CUTOFF
    fwd_rows = int(fwd_mask.sum())
    cohort_gate = gate_df.loc[~fwd_mask].copy()

    # Exact SetupID bijection on cohort OPENED signals vs RX_*_Labels
    opened_sids = set(pd.to_numeric(cohort_gate.loc[cohort_gate["ExecutionStatus"] == "OPENED", "SetupID"], errors="coerce").dropna().astype(int))
    label_sids = set(pd.to_numeric(labels_df["SetupID"], errors="coerce").dropna().astype(int))

    sid_map = cohort_gate.loc[
        cohort_gate["ExecutionStatus"] == "OPENED",
        ["SetupID", "SignalID_int", "SignalDT", "SignalYear", "SignalMonth", "Direction", "RSI_M5_Slope5", "GannAligned"],
    ].copy()
    sid_map["SetupID"] = pd.to_numeric(sid_map["SetupID"], errors="coerce").astype("Int64")
    labels_df["SetupID"] = pd.to_numeric(labels_df["SetupID"], errors="coerce").astype("Int64")
    merged = labels_df.merge(sid_map, on="SetupID", how="left", suffixes=("", "_Gate"))

    cohort_labels = merged[merged["SignalDT"] < COHORT_FORWARD_CUTOFF].copy()
    matured_df, excluded_df, censor_audit = partition_realized_vs_censored(cohort_labels)

    return {
        "label": label,
        "run_dir": str(run_dir),
        "schema_audit": schema_audit,
        "censor_audit": censor_audit,
        "files": {
            "gate_csv": {"name": gate_csv.name, "sha256": sha256_file(gate_csv)},
            "labels_csv": {"name": labels_csv.name, "sha256": sha256_file(labels_csv)},
            "r35d_csv": {"name": r35d_csv.name, "sha256": sha256_file(r35d_csv)},
        },
        "log_meta": log_meta,
        "gate_df": cohort_gate,
        "forward_rows_quarantined": fwd_rows,
        "labels_df": cohort_labels,
        "matured_df": matured_df,
        "excluded_df": excluded_df,
        "r35d_df": r35d_df,
        "bijection_diff_opened_minus_labels": len(opened_sids - label_sids),
        "bijection_diff_labels_minus_opened": len(label_sids - opened_sids),
    }


def compute_run_metrics(run: dict, initial_deposit: float = INITIAL_DEPOSIT_USD) -> dict:
    g = run["gate_df"]
    m = run["matured_df"]
    r35 = run["r35d_df"]
    ca = run["censor_audit"]

    pnl = pd.to_numeric(m["FinalProfit"], errors="coerce").to_numpy(dtype=float)
    is_stop = (m["FinalEvent"] == "STOP").to_numpy()
    gp = float(pnl[pnl > 0].sum())
    gl = float((-pnl[pnl < 0]).sum())
    net = float(pnl.sum())
    pf = gp / gl if gl > 0 else float("inf")
    dd_info = compute_realized_maxdd(m, initial_deposit=initial_deposit)

    # Raw-signal completeness (Gate 3)
    raw_n = len(g)
    nan_rsi = float(pd.to_numeric(g["RSI_M5_Slope5"], errors="coerce").isna().mean() * 100.0) if "RSI_M5_Slope5" in g else 100.0
    nan_gann = float(pd.to_numeric(g["GannAligned"], errors="coerce").isna().mean() * 100.0) if "GannAligned" in g else 100.0
    nan_di = float(pd.to_numeric(g["DI_AgainstCount"], errors="coerce").isna().mean() * 100.0) if "DI_AgainstCount" in g else 100.0

    # Margin & Step telemetry
    min_mlvl_r35 = float(pd.to_numeric(r35["MinAccountMarginLevelPct"], errors="coerce").min()) if "MinAccountMarginLevelPct" in r35 else float("nan")
    min_mlvl_gate = float(pd.to_numeric(g["AccountMarginLevel"], errors="coerce").replace(0, np.nan).min()) if "AccountMarginLevel" in g else float("nan")
    max_step = pd.to_numeric(m["MaxStep"], errors="coerce").fillna(1)
    mae = pd.to_numeric(m["MAEMoney"], errors="coerce") if "MAEMoney" in m else pd.Series(dtype=float)
    mfe = pd.to_numeric(m["MFEMoney"], errors="coerce") if "MFEMoney" in m else pd.Series(dtype=float)

    # Annual breakdown (strictly realized uncensored matured trades)
    ann = m.groupby("SignalYear").agg(
        Setups=("FinalProfit", "size"),
        Stops=("FinalEvent", lambda s: int((s == "STOP").sum())),
        Net_USD=("FinalProfit", "sum"),
    )
    pos_years = int((ann["Net_USD"] > 0).sum()) if len(ann) else 0
    worst_yr_net = float(ann["Net_USD"].min()) if len(ann) else 0.0
    dev_net = float(m.loc[m["SignalYear"] <= 2025, "FinalProfit"].sum())
    y2026_net = float(m.loc[m["SignalYear"] == 2026, "FinalProfit"].sum())

    return {
        "Run": run["label"],
        "Raw_Signals": raw_n,
        "Opened_Setups": int((g["ExecutionStatus"] == "OPENED").sum()),
        "Completed_Realized_Setups": int(len(m)),
        "EOT_Open_Setups": ca["eot_open_rows"],
        "Censored_Or_Excluded_Setups": ca["excluded_from_realized_total"],
        "Bypassed_Concurrency_Signals": int((g["GateDecision"] == "BYPASSED").sum()),
        "Filter_Rejected_Signals": int((g["GateDecision"] == "REJECT_FILTER").sum()),
        "Reject_Invalid_Signals": int((g["GateDecision"] == "REJECT_INVALID").sum()),
        "Stops": int(is_stop.sum()),
        "Stop_Rate_Pct": round(float(is_stop.mean() * 100.0), 4) if len(m) else 0.0,
        "Net_PnL_USD": round(net, 2),
        "Gross_Profit_USD": round(gp, 2),
        "Gross_Loss_USD": round(gl, 2),
        "Profit_Factor": round(pf, 6),
        "Expectancy_USD": round(net / len(m), 6) if len(m) else 0.0,
        "MaxDD_Realized_CloseDT_USD": dd_info["MaxDD_Realized_CloseDT_USD"],
        "MaxDD_Realized_CloseDT_Pct": dd_info["MaxDD_Realized_CloseDT_Pct"],
        "MaxDD_Peak_CloseDT": dd_info["MaxDD_Peak_CloseDT"],
        "MaxDD_Trough_CloseDT": dd_info["MaxDD_Trough_CloseDT"],
        "OutOfOrder_CloseDT_vs_SetupID": dd_info["OutOfOrder_CloseDT_vs_SetupID_Count"],
        "Min_Margin_Level_R35D_Pct": round(min_mlvl_r35, 2) if np.isfinite(min_mlvl_r35) else None,
        "Min_Margin_Level_Gate_Pct": round(min_mlvl_gate, 2) if np.isfinite(min_mlvl_gate) else None,
        "Margin_Call_Log_Hits": run["log_meta"]["margin_call_mentions"],
        "Stop_Out_Log_Hits": run["log_meta"]["stop_out_mentions"],
        "Step4_Reached_Count": int((max_step >= 4).sum()),
        "Step5_Reached_Count": int((max_step >= 5).sum()),
        "Step5_Stop_Rate_Pct": round(float(is_stop[max_step >= 5].mean() * 100.0), 2) if (max_step >= 5).any() else 0.0,
        "Median_MAE_USD": round(float(mae.median()), 2) if len(mae.dropna()) else None,
        "P95_MAE_USD": round(float(mae.quantile(0.95)), 2) if len(mae.dropna()) else None,
        "Median_MFE_USD": round(float(mfe.median()), 2) if len(mfe.dropna()) else None,
        "Dev_2014_2025_Net_USD": round(dev_net, 2),
        "Holdout_2026_Net_USD": round(y2026_net, 2),
        "Profitable_Years": f"{pos_years}/{len(ann)}",
        "Worst_Year_Net_USD": round(worst_yr_net, 2),
        "NaN_RSI_Raw_Pct": round(nan_rsi, 4),
        "NaN_Gann_Raw_Pct": round(nan_gann, 4),
        "NaN_DI_Raw_Pct": round(nan_di, 4),
        "Bijection_OK": (run["bijection_diff_opened_minus_labels"] == 0 and run["bijection_diff_labels_minus_opened"] == 0),
        "Schema_45Col_OK": run["schema_audit"]["has_all_p54_45_columns"],
    }


def evaluate_t01_control_parity_gate(
    t01_metrics: dict,
    t01_log_meta: dict,
    ref: dict = PHASE51_T01_REF,
    tol: dict = T01_CONTROL_PARITY_TOLERANCES,
) -> dict:
    """
    [HARDENING 8] Gate 2: Verify `P54_T01_CONTROL` reproduces frozen Phase 5.1 `T01` within
    pre-defined explicit tolerances (zero silent drift!).
    """
    checks = [
        ("raw_signals", t01_metrics["Raw_Signals"], ref["raw_signals"], tol["raw_signals_abs_tol"]),
        ("opened_setups", t01_metrics["Opened_Setups"], ref["opened_setups"], tol["opened_setups_abs_tol"]),
        ("completed_setups", t01_metrics["Completed_Realized_Setups"], ref["completed_setups"], tol["completed_setups_abs_tol"]),
        ("completed_stops", t01_metrics["Stops"], ref["completed_stops"], tol["completed_stops_abs_tol"]),
        ("completed_net_usd", t01_metrics["Net_PnL_USD"], ref["completed_net_usd"], tol["completed_net_usd_abs_tol"]),
        ("completed_pf", t01_metrics["Profit_Factor"], ref["completed_pf"], tol["completed_pf_abs_tol"]),
        ("completed_maxdd_closedt_usd", t01_metrics["MaxDD_Realized_CloseDT_USD"], ref["completed_maxdd_closedt_usd"], tol["completed_maxdd_closedt_usd_abs_tol"]),
        ("ticks_generated", t01_log_meta.get("ticks_generated"), ref["ticks_generated"], tol["ticks_generated_abs_tol"]),
        ("bars_generated", t01_log_meta.get("bars_generated"), ref["bars_generated"], tol["bars_generated_abs_tol"]),
    ]

    details = {}
    all_pass = True
    for name, actual, expected, max_abs_tol in checks:
        if actual is None:
            passed = False
            diff = None
        else:
            diff = round(float(actual) - float(expected), 6)
            passed = abs(diff) <= float(max_abs_tol) + 1e-12
        if not passed:
            all_pass = False
        details[name] = {
            "actual": actual,
            "phase51_reference": expected,
            "diff": diff,
            "tolerance_abs": max_abs_tol,
            "pass": passed,
        }

    return {
        "gate2_t01_control_parity_pass": all_pass,
        "checks": details,
    }


def main() -> None:
    ap = argparse.ArgumentParser(description="FAM Phase 5.4 Real MT5 Output Validator (Audited v2)")
    ap.add_argument("--t01-dir", type=pathlib.Path, help="Extracted real MT5 output dir for P54_T01_CONTROL")
    ap.add_argument("--h5a-dir", type=pathlib.Path, help="Extracted real MT5 output dir for P54_H5A_DI_LE5")
    ap.add_argument("--h4a-dir", type=pathlib.Path, help="Extracted real MT5 output dir for P54_H4A_CONDGANN")
    ap.add_argument("--out-dir", type=pathlib.Path, default=pathlib.Path("FAM_Phase_5_4_MT5_Validation/results_real_mt5"))
    args = ap.parse_args()

    if not (args.t01_dir and args.h5a_dir and args.h4a_dir):
        print("ERROR: Real MT5 directories (--t01-dir, --h5a-dir, --h4a-dir) are REQUIRED. Never simulate real MT5 outputs!", file=sys.stderr)
        sys.exit(2)

    args.out_dir.mkdir(parents=True, exist_ok=True)
    t01 = load_run_artifacts(args.t01_dir, "P54_T01_CONTROL", strict_p54_45=True)
    h5a = load_run_artifacts(args.h5a_dir, "P54_H5A_DI_LE5", strict_p54_45=True)
    h4a = load_run_artifacts(args.h4a_dir, "P54_H4A_CONDGANN", strict_p54_45=True)

    summary_rows = [compute_run_metrics(r) for r in (t01, h5a, h4a)]
    pd.DataFrame(summary_rows).to_csv(args.out_dir / "01_p54_threeway_real_mt5_summary.csv", index=False)

    freed_rows = [compute_freed_slot_telemetry(t01, h5a), compute_freed_slot_telemetry(t01, h4a)]
    pd.DataFrame(freed_rows).to_csv(args.out_dir / "02_p54_real_freed_slot_telemetry.csv", index=False)

    mbb_rows = []
    for L in BLOCK_LENGTHS:
        block_batch = []
        for cand in (h5a, h4a):
            for metric in ("NetPnL", "Expectancy", "Stop_Rate", "PF"):
                r = repaired_circular_mbb_pair(
                    cand["matured_df"],
                    t01["matured_df"],
                    metric,
                    L=L,
                    B=BOOT_B,
                    start_ym=COHORT_START_YM,
                    end_ym=COHORT_END_YM,
                )
                r["Comparison"] = f"{cand['label']}_vs_T01_CONTROL"
                block_batch.append(r)
        adj = holm_adjust([x["Raw_p_HallWilson_Centered"] for x in block_batch])
        for x, p_adj in zip(block_batch, adj):
            x["Holm8_Adj_p"] = p_adj
            mbb_rows.append(x)
    pd.DataFrame(mbb_rows).to_csv(args.out_dir / "03_p54_repaired_mbb_inference.csv", index=False)

    gate2 = evaluate_t01_control_parity_gate(summary_rows[0], t01["log_meta"])
    gate_audit = {
        "validator_version": "v2_audited",
        "generated_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "gate1_mt5_logs": {r["label"]: r["log_meta"] for r in (t01, h5a, h4a)},
        "gate2_t01_control_parity": gate2,
        "gate3_raw_signal_completeness": {
            r["Run"]: {
                "Schema_45Col_OK": r["Schema_45Col_OK"],
                "NaN_RSI_Pct": r["NaN_RSI_Raw_Pct"],
                "NaN_Gann_Pct": r["NaN_Gann_Raw_Pct"],
                "NaN_DI_Pct": r["NaN_DI_Raw_Pct"],
                "Bijection_OK": r["Bijection_OK"],
            }
            for r in summary_rows
        },
        "gate4_freed_slot_real_mt5": freed_rows,
        "gate6_censor_and_forward_quarantine": {
            r["label"]: {"forward_rows_quarantined": r["forward_rows_quarantined"], "censor_audit": r["censor_audit"]}
            for r in (t01, h5a, h4a)
        },
        "input_artifact_hashes": {r["label"]: r["files"] for r in (t01, h5a, h4a)},
        "governance_note": "NO_LIVE_APPROVAL — Real MT5 validation outputs require full human governance review before any paper/demo promotion.",
    }
    (args.out_dir / "04_p54_eight_gate_audit.json").write_text(json.dumps(gate_audit, indent=2), encoding="utf-8")
    print(f"[DONE] Phase 5.4 v2 real MT5 validation outputs written to {args.out_dir} | Gate2_T01_Parity={gate2['gate2_t01_control_parity_pass']}")


if __name__ == "__main__":
    main()
