#!/usr/bin/env python3
"""
FAM Phase 5.4 — Script 02 (Audited v4 — Atomic, Pinned, Unified-Quarantine & Conservative-Holm)
-----------------------------------------------------------------------------------------------
Resolves ALL 4 items identified in independent audit of validator_audit_v3:

  [v4 FIX 1] TRUE ATOMIC OUTPUT PUBLICATION:
             ALL computations, gates, Circular MBB draws, Holm adjustments, and CSV/JSON
             serializations run strictly BEFORE publishing ANY output file. If ANY step —
             including MBB, Holm, or serialization — fails or raises an exception, ZERO
             comparison reports remain on disk (`01_*`, `02_*`, `03_*`, `04_*` are never
             published and any stale files are purged), ONLY `00_FAIL_CLOSED_AUDIT_BLOCKED.json`
             is atomically written, and the process exits with a non-zero exit code.

  [v4 FIX 2] EXPLICIT ENVIRONMENT PINNING (`EXPECTED_MT5_ENVIRONMENT`):
             Gate 1 explicitly pins expected Broker (`LiteFinance-MT5-Demo`), MT5 Agent Build
             (`6410`), Symbol (`XAUUSD`), Period (`M1`), Modeling (`generating based on real ticks`),
             Deposit (`100000.0 USD`), Leverage (`1:100`), Date Window (`effective_start_time`,
             `history_sync_range`, `ticks_sync_range`), AND Release-build requirement
             (`is_debug_build == False`). Identical wrong values across all 3 runs FAIL CLOSED.

  [v4 FIX 3] UNIFIED FORWARD QUARANTINE ACROSS ALL 3 TABLES (`SignalGate`, `Labels`, `R35D`):
             Applies the SAME cutoff (`SignalDT >= 2026-08-21`) cleanly across `Phase5_SignalGate`,
             `RX_*_Labels`, and `FAM_R35D`. 3-way SetupID bijection runs strictly on Cohort rows
             (`< 2026-08-21`); Forward rows are quarantined, verified for forward 3-way consistency,
             counted separately, excluded from Cohort metrics/MBB, and NEVER misclassified as
             Cohort orphans.

  [v4 FIX 4] PRINCIPLED, REPRODUCIBLE HOLM FAMILYWISE ADJUSTMENT FOR `NOT_ESTIMABLE` HYPOTHESES:
             NEVER silently shrinks family size `m` when a hypothesis is `NOT_ESTIMABLE` (e.g. PF
             with zero gross loss). Default policy `PRESERVE_FULL_FAMILY_CONSERVATIVE` keeps full
             planned family size `M_planned` in the Holm denominator `(M_planned - rank)` (equivalent
             to conservative worst-case null `p = 1.0` for `NOT_ESTIMABLE` rows) and logs explicit
             `Holm_Policy`, `Holm_Family_M_Planned`, `Holm_Family_M_Estimable`,
             `Holm_Family_M_NotEstimable`, `Estimability_Status`, `Estimability_Reason`, and
             `Holm_Status`. Optional strict policy `FAIL_CLOSED_ON_NOT_ESTIMABLE` fails closed on
             any `NOT_ESTIMABLE` hypothesis.

  [ALL v2 & v3 GUARANTEES PRESERVED]:
             - Strict mandatory 7 columns in `partition_realized_vs_censored` (zero permissive defaults)
             - Explicit deterministic MBB seed (`METRIC_SEED_OFFSET`; zero Python `hash()`)
             - Complete contiguous 152-month calendar (`2014-01..2026-08`; zero-trade months preserved)
             - Realized MaxDD strictly ordered by real `CloseDT` (`["CloseDT", "SetupID"]`, mergesort)
             - Freed-Slot matching strictly on unique `SignalID` with identity & censor guards
             - Strict 45-column Phase 5.4 CSV schema & streaming UTF-16LE Build 6410 journal parser.

Usage (AFTER running all 3 isolated builds on real Windows MetaTrader 5 Strategy Tester):
  python3 02_validate_p54_real_mt5_outputs_v4.py \
      --t01-dir /path/to/real_mt5_outputs/P54_T01_CONTROL \
      --h5a-dir /path/to/real_mt5_outputs/P54_H5A_DI_LE5 \
      --h4a-dir /path/to/real_mt5_outputs/P54_H4A_CONDGANN \
      --out-dir FAM_Phase_5_4_MT5_Validation/results_real_mt5
"""

from __future__ import annotations

import argparse
import codecs
import hashlib
import io
import json
import os
import pathlib
import re
import sys
import tempfile
from datetime import datetime, timezone

import numpy as np
import pandas as pd

# ---------------------------------------------------------------------------
# Frozen Constants, Pinned Environment, Strict Schemas & Pre-Defined Tolerances
# ---------------------------------------------------------------------------
COHORT_START_YM = "2014-01"
COHORT_END_YM = "2026-08"
COHORT_FORWARD_CUTOFF = pd.Timestamp("2026-08-21")
INITIAL_DEPOSIT_USD = 100_000.0

BOOT_B = 20_000
BOOT_SEED = 20260504
BLOCK_LENGTHS = [1, 3, 6, 12]

HOLM_POLICY_CONSERVATIVE = "PRESERVE_FULL_FAMILY_CONSERVATIVE"
HOLM_POLICY_FAIL_CLOSED = "FAIL_CLOSED_ON_NOT_ESTIMABLE"
VALID_HOLM_POLICIES = (HOLM_POLICY_CONSERVATIVE, HOLM_POLICY_FAIL_CLOSED)

METRIC_SEED_OFFSET: dict[str, int] = {
    "NetPnL": 11,
    "Expectancy": 23,
    "Stop_Rate": 37,
    "PF": 53,
    "MaxDD": 71,
}

# [v4 FIX 2] Explicitly pinned MT5 Strategy Tester environment for Phase 5.4
EXPECTED_MT5_ENVIRONMENT: dict[str, object] = {
    "broker_server": "LiteFinance-MT5-Demo",
    "agent_build": 6410,
    "symbol": "XAUUSD",
    "period": "M1",
    "modeling_mode_substr": "generating based on real ticks",
    "initial_deposit_usd": 100_000.0,
    "deposit_currency": "USD",
    "leverage": "1:100",
    "effective_start_time": "2014.01.03 00:00",
    "history_sync_range": "2014.01.01 to 2026.08.20",
    "ticks_sync_range": "2014.01.01 to 2026.08.20",
    "allow_debug_build": False,
}

# Strictly mandatory columns in RX_*_Labels.csv (ZERO permissive defaults!)
REQUIRED_LABEL_COLUMNS: tuple[str, ...] = (
    "SetupID",
    "FinalEvent",
    "CloseTime",
    "FinalProfit",
    "IsCensored",
    "IsFinalized",
    "CensorReason",
)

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

FINAL_COMPARISON_OUTPUTS: tuple[str, ...] = (
    "01_p54_threeway_real_mt5_summary.csv",
    "02_p54_real_freed_slot_telemetry.csv",
    "03_p54_repaired_mbb_inference.csv",
    "04_p54_eight_gate_audit.json",
)
BLOCKED_AUDIT_FILE = "00_FAIL_CLOSED_AUDIT_BLOCKED.json"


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
    """Explicit deterministic seed per (metric, block length L). Zero use of Python hash()."""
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


def _atomic_write_bytes(target: pathlib.Path, data: bytes) -> None:
    """Write bytes to a sibling temporary file and atomically os.replace onto target."""
    fd, tmp_name = tempfile.mkstemp(prefix=f".tmp_{target.name}_", dir=str(target.parent))
    tmp_path = pathlib.Path(tmp_name)
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(data)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp_path, target)
    except Exception:
        if tmp_path.exists():
            tmp_path.unlink()
        raise


# ---------------------------------------------------------------------------
# Streaming Real Phase 5.1 / Build 6410 MT5 Journal Parser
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
    """Stream-parse real MT5 Strategy Tester .log (UTF-16LE / UTF-16BE / UTF-8) in constant low memory."""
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
# Strict Schema, SignalID, SetupID Bijection & Unified Forward Quarantine
# ---------------------------------------------------------------------------
def validate_signal_gate_schema(df: pd.DataFrame, strict_p54_45: bool = True) -> dict:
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


def _extract_positive_int_ids(series: pd.Series) -> tuple[pd.Series, int, int]:
    num = pd.to_numeric(series, errors="coerce")
    invalid_mask = num.isna() | ((num % 1) != 0) | (num <= 0)
    invalid_cnt = int(invalid_mask.sum())
    valid = num.loc[~invalid_mask].astype("int64")
    dup_cnt = int(valid.duplicated().sum())
    return valid, invalid_cnt, dup_cnt


def validate_setup_id_bijection(gate_df: pd.DataFrame, labels_df: pd.DataFrame, r35d_df: pd.DataFrame, label: str) -> dict:
    """Strict 3-way SetupID bijection & orphan audit across SignalGate (OPENED), Labels, and R35D."""
    if "SetupID" not in gate_df.columns or "SetupID" not in labels_df.columns or "SetupID" not in r35d_df.columns:
        raise ValueError(f"[{label}] Missing required SetupID column in SignalGate, Labels, or R35D!")

    opened_mask = gate_df["ExecutionStatus"] == "OPENED"
    opened_valid, opened_invalid, opened_dups = _extract_positive_int_ids(gate_df.loc[opened_mask, "SetupID"])
    lbl_valid, lbl_invalid, lbl_dups = _extract_positive_int_ids(labels_df["SetupID"])
    r35_valid, r35_invalid, r35_dups = _extract_positive_int_ids(r35d_df["SetupID"])

    non_opened_sids = pd.to_numeric(gate_df.loc[~opened_mask, "SetupID"], errors="coerce").dropna()
    non_opened_pos = set(non_opened_sids[non_opened_sids > 0].astype("int64").tolist())

    set_open = set(opened_valid.tolist())
    set_lbl = set(lbl_valid.tolist())
    set_r35 = set(r35_valid.tolist())

    orphan_opened_without_label = sorted(set_open - set_lbl)
    orphan_label_without_opened = sorted(set_lbl - set_open)
    orphan_opened_without_r35d = sorted(set_open - set_r35)
    orphan_r35d_without_opened = sorted(set_r35 - set_open)
    non_opened_in_labels = sorted(non_opened_pos & set_lbl)

    bijection_ok = (
        opened_invalid == 0
        and lbl_invalid == 0
        and r35_invalid == 0
        and opened_dups == 0
        and lbl_dups == 0
        and r35_dups == 0
        and len(orphan_opened_without_label) == 0
        and len(orphan_label_without_opened) == 0
        and len(orphan_opened_without_r35d) == 0
        and len(orphan_r35d_without_opened) == 0
        and len(non_opened_in_labels) == 0
    )

    return {
        "bijection_3way_ok": bijection_ok,
        "opened_count": int(opened_mask.sum()),
        "labels_count": int(len(labels_df)),
        "r35d_count": int(len(r35d_df)),
        "invalid_setup_ids": {"opened": opened_invalid, "labels": lbl_invalid, "r35d": r35_invalid},
        "duplicate_setup_ids": {"opened": opened_dups, "labels": lbl_dups, "r35d": r35_dups},
        "orphan_opened_without_label": len(orphan_opened_without_label),
        "orphan_label_without_opened": len(orphan_label_without_opened),
        "orphan_opened_without_r35d": len(orphan_opened_without_r35d),
        "orphan_r35d_without_opened": len(orphan_r35d_without_opened),
        "non_opened_setup_ids_in_labels": len(non_opened_in_labels),
        "sample_orphans": {
            "opened_without_label": orphan_opened_without_label[:10],
            "label_without_opened": orphan_label_without_opened[:10],
            "opened_without_r35d": orphan_opened_without_r35d[:10],
            "r35d_without_opened": orphan_r35d_without_opened[:10],
        },
    }


def partition_cohort_and_forward_tables(
    gate_df: pd.DataFrame,
    labels_df: pd.DataFrame,
    r35d_df: pd.DataFrame,
    label: str,
    cutoff: pd.Timestamp = COHORT_FORWARD_CUTOFF,
) -> dict:
    """
    [v4 FIX 3] Unified Forward Quarantine across ALL THREE tables (`SignalGate`, `Labels`, `R35D`)
    using the exact same cutoff (`SignalDT >= cutoff`):
      - Partitions `gate_df` into `cohort_gate` (< cutoff) and `forward_gate` (>= cutoff).
      - Identifies exact `cohort_opened_sids` and `forward_opened_sids` (asserting zero overlap).
      - Partitions `labels_df` and `r35d_df` using the exact same cutoff (`forward_opened_sids` plus
        optional `Step1FillTime >= cutoff` on unmatched labels so forward rows are NEVER misclassified
        as cohort orphans!).
      - Audits 3-way SetupID bijection separately on Cohort AND on Forward!
    """
    if "SetupID" not in labels_df.columns or "SetupID" not in r35d_df.columns:
        raise ValueError(f"[{label}] Missing required SetupID column in Labels or R35D!")

    fwd_gate_mask = gate_df["SignalDT"] >= cutoff
    cohort_gate = gate_df.loc[~fwd_gate_mask].copy()
    forward_gate = gate_df.loc[fwd_gate_mask].copy()

    cohort_open_sids_s, _, _ = _extract_positive_int_ids(cohort_gate.loc[cohort_gate["ExecutionStatus"] == "OPENED", "SetupID"])
    fwd_open_sids_s, _, _ = _extract_positive_int_ids(forward_gate.loc[forward_gate["ExecutionStatus"] == "OPENED", "SetupID"])
    cohort_open_sids = set(cohort_open_sids_s.tolist())
    fwd_open_sids = set(fwd_open_sids_s.tolist())

    overlap = sorted(cohort_open_sids & fwd_open_sids)
    if overlap:
        raise ValueError(f"[{label}] SetupID collision between Cohort and Forward partitions: {overlap[:10]}")

    # Partition RX_*_Labels.csv cleanly by unified cutoff
    lbl_sid_num = pd.to_numeric(labels_df["SetupID"], errors="coerce")
    lbl_in_fwd = lbl_sid_num.isin(fwd_open_sids)
    if "Step1FillTime" in labels_df.columns:
        step1_dt = pd.to_datetime(labels_df["Step1FillTime"], format="%Y.%m.%d %H:%M:%S", errors="coerce")
        lbl_in_fwd = lbl_in_fwd | ((~lbl_sid_num.isin(cohort_open_sids)) & step1_dt.notna() & (step1_dt >= cutoff))
    forward_labels = labels_df.loc[lbl_in_fwd].copy()
    cohort_labels = labels_df.loc[~lbl_in_fwd].copy()

    # Partition FAM_R35D_*.csv cleanly by unified cutoff (exact SetupID membership in forward set)
    r35_sid_num = pd.to_numeric(r35d_df["SetupID"], errors="coerce")
    fwd_label_sids_s, _, _ = _extract_positive_int_ids(forward_labels["SetupID"])
    fwd_known_sids = fwd_open_sids | set(fwd_label_sids_s.tolist())
    r35_in_fwd = r35_sid_num.isin(fwd_known_sids)
    forward_r35d = r35d_df.loc[r35_in_fwd].copy()
    cohort_r35d = r35d_df.loc[~r35_in_fwd].copy()

    # Independent 3-way bijection audits on Cohort AND on Forward
    cohort_bijection = validate_setup_id_bijection(cohort_gate, cohort_labels, cohort_r35d, f"{label}:COHORT")
    forward_bijection = validate_setup_id_bijection(forward_gate, forward_labels, forward_r35d, f"{label}:FORWARD")

    # Classify forward sample status per Phase 5.4 governance rule (>=12 months AND >=250 raw setups)
    fwd_raw_n = int(len(forward_gate))
    fwd_months = int(forward_gate["SignalDT"].dt.to_period("M").nunique()) if fwd_raw_n > 0 else 0
    if fwd_raw_n == 0 and len(forward_labels) == 0 and len(forward_r35d) == 0:
        fwd_status = "NO_FORWARD_ROWS"
    elif fwd_months < 12 or fwd_raw_n < 250:
        fwd_status = "INSUFFICIENT_FORWARD_SAMPLE_QUARANTINED"
    else:
        fwd_status = "ELIGIBLE_SEPARATE_FORWARD_AUDIT_QUARANTINED"

    forward_audit = {
        "cutoff_date": cutoff.strftime("%Y-%m-%d"),
        "forward_raw_signals": fwd_raw_n,
        "forward_opened_setups": int((forward_gate["ExecutionStatus"] == "OPENED").sum()),
        "forward_labels_rows": int(len(forward_labels)),
        "forward_r35d_rows": int(len(forward_r35d)),
        "forward_calendar_months": fwd_months,
        "forward_sample_status": fwd_status,
        "forward_3way_bijection_ok": forward_bijection["bijection_3way_ok"],
        "forward_bijection_detail": forward_bijection,
    }

    return {
        "cohort_gate": cohort_gate,
        "cohort_labels_raw": cohort_labels,
        "cohort_r35d": cohort_r35d,
        "cohort_bijection": cohort_bijection,
        "forward_gate": forward_gate,
        "forward_labels": forward_labels,
        "forward_r35d": forward_r35d,
        "forward_audit": forward_audit,
    }


# ---------------------------------------------------------------------------
# Strict EOT_OPEN & Censored-Trade Separation (ZERO Permissive Fallbacks)
# ---------------------------------------------------------------------------
def partition_realized_vs_censored(labels_df: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame, dict]:
    missing = [c for c in REQUIRED_LABEL_COLUMNS if c not in labels_df.columns]
    if missing:
        raise ValueError(
            f"RX_*_Labels.csv missing required column(s): {missing}. "
            f"Fail-closed: permissive defaults are strictly forbidden!"
        )

    df = labels_df.copy()

    for flag_col in ("IsCensored", "IsFinalized"):
        num_flag = pd.to_numeric(df[flag_col], errors="coerce")
        if num_flag.isna().any():
            raise ValueError(
                f"RX_*_Labels.csv contains {int(num_flag.isna().sum())} null/non-numeric value(s) in mandatory column '{flag_col}'!"
            )
        invalid_vals = set(num_flag.unique().tolist()) - {0, 1, 0.0, 1.0}
        if invalid_vals:
            raise ValueError(
                f"RX_*_Labels.csv contains invalid non-binary value(s) in '{flag_col}': {sorted(invalid_vals)} (allowed: 0 or 1)!"
            )
        df[flag_col] = num_flag.astype("int64")

    df["CloseDT"] = pd.to_datetime(df["CloseTime"], format="%Y.%m.%d %H:%M:%S", errors="coerce")
    df["FinalProfit"] = pd.to_numeric(df["FinalProfit"], errors="coerce")

    is_tp_or_stop = df["FinalEvent"].isin(["TP", "STOP"])
    is_uncensored = df["IsCensored"] == 0
    is_finalized = df["IsFinalized"] == 1
    c_str = df["CensorReason"].fillna("").astype(str).str.strip()
    no_censor_reason = (c_str == "") | (c_str.str.lower() == "nan") | (c_str.str.upper() == "NONE")
    has_close_dt = df["CloseDT"].notna()
    has_profit = df["FinalProfit"].notna()

    realized_mask = is_tp_or_stop & is_uncensored & is_finalized & no_censor_reason & has_close_dt & has_profit
    realized = df.loc[realized_mask].copy()
    excluded = df.loc[~realized_mask].copy()

    realized["SetupID_int"] = pd.to_numeric(realized["SetupID"], errors="coerce").astype("int64")
    realized = realized.sort_values(["CloseDT", "SetupID_int"], kind="mergesort").reset_index(drop=True)

    missing_closedt_tp_stop = int((is_tp_or_stop & ~has_close_dt).sum())
    missing_profit_tp_stop = int((is_tp_or_stop & ~has_profit).sum())

    audit = {
        "total_cohort_label_rows": int(len(df)),
        "realized_matured_rows": int(len(realized)),
        "excluded_from_realized_total": int(len(excluded)),
        "eot_open_rows": int((df["FinalEvent"] == "EOT_OPEN").sum()),
        "censored_flag_rows": int((~is_uncensored).sum()),
        "unfinalized_rows": int((~is_finalized).sum()),
        "missing_closedt_among_tp_stop": missing_closedt_tp_stop,
        "missing_profit_among_tp_stop": missing_profit_tp_stop,
        "excluded_reported_profit_sum_usd": round(float(excluded["FinalProfit"].fillna(0.0).sum()), 2),
        "realized_data_integrity_ok": (missing_closedt_tp_stop == 0 and missing_profit_tp_stop == 0),
    }
    return realized, excluded, audit


# ---------------------------------------------------------------------------
# Realized MaxDD Strictly Ordered by Real CloseDT
# ---------------------------------------------------------------------------
def compute_realized_maxdd(matured_df: pd.DataFrame, initial_deposit: float = INITIAL_DEPOSIT_USD) -> dict:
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
    eq_with_start = np.insert(equity, 0, initial_deposit)
    running_peak = np.maximum.accumulate(eq_with_start)[1:]
    dd_usd = running_peak - equity
    dd_pct = np.where(running_peak > 0, (dd_usd / running_peak) * 100.0, 0.0)

    trough_idx = int(np.argmax(dd_usd))
    max_dd_val = float(dd_usd[trough_idx])
    max_dd_pct = float(dd_pct[trough_idx])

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
# Contiguous Monthly Calendar, Circular MBB & [v4 FIX 4] Conservative Holm Policy
# ---------------------------------------------------------------------------
def build_contiguous_monthly_calendar(start_ym: str = COHORT_START_YM, end_ym: str = COHORT_END_YM) -> list[str]:
    pr = pd.period_range(start=start_ym, end=end_ym, freq="M")
    if len(pr) == 0:
        raise ValueError(f"Empty calendar range: {start_ym} .. {end_ym}")
    return [str(p) for p in pr]


def aggregate_monthly_contiguous(df: pd.DataFrame, calendar_months: list[str], month_col: str = "SignalMonth") -> dict[str, np.ndarray]:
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
    calendar_months = build_contiguous_monthly_calendar(start_ym, end_ym)
    T = len(calendar_months)
    a1 = aggregate_monthly_contiguous(df_cand, calendar_months, month_col=month_col)
    a0 = aggregate_monthly_contiguous(df_ctrl, calendar_months, month_col=month_col)

    def stat_fn(n, net, gp, gl, st):
        if metric == "NetPnL":
            return net.sum(axis=-1)
        if metric == "Expectancy":
            tot_n = np.asarray(n.sum(axis=-1), dtype=float)
            tot_net = np.asarray(net.sum(axis=-1), dtype=float)
            out = np.zeros_like(tot_net, dtype=float)
            return np.divide(tot_net, tot_n, out=out, where=(tot_n > 0))
        if metric == "Stop_Rate":
            tot_n = np.asarray(n.sum(axis=-1), dtype=float)
            tot_st = np.asarray(st.sum(axis=-1), dtype=float)
            out = np.zeros_like(tot_st, dtype=float)
            return np.divide(tot_st, tot_n, out=out, where=(tot_n > 0)) * 100.0
        if metric == "PF":
            tot_gp = np.asarray(gp.sum(axis=-1), dtype=float)
            tot_gl = np.asarray(gl.sum(axis=-1), dtype=float)
            out = np.full_like(tot_gp, np.nan, dtype=float)
            return np.divide(tot_gp, tot_gl, out=out, where=(tot_gl > 0))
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
    if len(d_boot) == 0 or not np.isfinite(obs):
        est_status = "NOT_ESTIMABLE"
        est_reason = "NON_FINITE_OBS_OR_ZERO_VALID_BOOT_DRAWS"
        p_centered = None
        ci_lo_out = None
        ci_hi_out = None
        obs_out = None if not np.isfinite(obs) else round(obs, 6)
    else:
        est_status = "ESTIMABLE"
        est_reason = "OK"
        p_centered = round(float((1 + np.sum(np.abs(d_boot - obs) >= abs(obs))) / (len(d_boot) + 1)), 6)
        ci_lo, ci_hi = np.percentile(d_boot, [2.5, 97.5])
        ci_lo_out = round(float(ci_lo), 6)
        ci_hi_out = round(float(ci_hi), 6)
        obs_out = round(obs, 6)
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
        "Valid_Bootstrap_Draws": int(len(d_boot)),
        "Estimability_Status": est_status,
        "Estimability_Reason": est_reason,
        "Observed_Diff": obs_out,
        "CI95_Lo": ci_lo_out,
        "CI95_Hi": ci_hi_out,
        "Raw_p_HallWilson_Centered": p_centered,
    }


def holm_adjust_with_policy(
    pvals: list[float | None],
    policy: str = HOLM_POLICY_CONSERVATIVE,
) -> dict:
    """
    [v4 FIX 4] Explicit, principled, reproducible Holm-Bonferroni adjustment with ZERO silent family shrinkage:
      - `PRESERVE_FULL_FAMILY_CONSERVATIVE` (default):
          Preserves FULL planned family size `M_planned = len(pvals)`.
          Each `NOT_ESTIMABLE` (`None` / NaN / out-of-[0,1]) hypothesis is kept in the family
          at conservative worst-case null `p_eff = 1.0`, receives `Holm_Adj_p = None` and
          `Holm_Status = 'NOT_ESTIMABLE_CONSERVATIVE_M_PRESERVED'`, and estimable hypotheses are
          adjusted with denominator `(M_planned - rank)` (guaranteeing conservative FWER control!).
      - `FAIL_CLOSED_ON_NOT_ESTIMABLE`:
          Raises ValueError immediately if ANY hypothesis in the family is `NOT_ESTIMABLE` or invalid.
      - Any numeric p-value outside `[0.0, 1.0]` raises ValueError under ALL policies!
    """
    if policy not in VALID_HOLM_POLICIES:
        raise ValueError(f"Unsupported Holm policy: {policy!r}. Allowed: {VALID_HOLM_POLICIES}")

    M_planned = len(pvals)
    if M_planned == 0:
        raise ValueError("Holm family cannot be empty (M_planned == 0)!")

    eff_p = np.ones(M_planned, dtype=float)
    is_est = [False] * M_planned

    for i, p in enumerate(pvals):
        if p is None:
            if policy == HOLM_POLICY_FAIL_CLOSED:
                raise ValueError(f"Holm policy {policy} rejected NOT_ESTIMABLE (None) p-value at family index {i}!")
            eff_p[i] = 1.0
            is_est[i] = False
        else:
            pf = float(p)
            if not np.isfinite(pf):
                if policy == HOLM_POLICY_FAIL_CLOSED:
                    raise ValueError(f"Holm policy {policy} rejected non-finite p-value ({p}) at family index {i}!")
                eff_p[i] = 1.0
                is_est[i] = False
            elif pf < 0.0 or pf > 1.0:
                raise ValueError(f"Invalid p-value outside [0, 1] at family index {i}: {pf}")
            else:
                eff_p[i] = pf
                is_est[i] = True

    # Standard Holm step-down on FULL planned family M_planned (NOT_ESTIMABLE rows sort to the end at p_eff=1.0)
    order = np.argsort(eff_p, kind="mergesort")
    adj_full = np.empty(M_planned, dtype=float)
    running_max = 0.0
    for rank, idx in enumerate(order):
        val = min(1.0, float(eff_p[idx]) * (M_planned - rank))
        running_max = max(running_max, val)
        adj_full[idx] = running_max

    adjusted_p: list[float | None] = []
    statuses: list[str] = []
    for i in range(M_planned):
        if is_est[i]:
            adjusted_p.append(round(float(adj_full[i]), 6))
            statuses.append("ESTIMABLE_ADJUSTED_FULL_M")
        else:
            adjusted_p.append(None)
            statuses.append("NOT_ESTIMABLE_CONSERVATIVE_M_PRESERVED")

    m_est = int(sum(is_est))
    m_not_est = M_planned - m_est
    return {
        "policy": policy,
        "M_planned": M_planned,
        "M_estimable": m_est,
        "M_not_estimable": m_not_est,
        "adjusted_p": adjusted_p,
        "statuses": statuses,
    }


# ---------------------------------------------------------------------------
# Freed-Slot Matching Strictly by Unique SignalID + Identity Guards
# ---------------------------------------------------------------------------
def compute_freed_slot_telemetry(t01_run: dict, cand_run: dict) -> dict:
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

    mat = cand_run["matured_df"][["SetupID_int", "FinalEvent", "FinalProfit"]].copy()
    exc = cand_run["excluded_df"][["SetupID", "FinalEvent"]].copy()
    exc["SetupID_int"] = pd.to_numeric(exc["SetupID"], errors="coerce").astype("Int64")

    freed_realized = freed.merge(mat, on="SetupID_int", how="inner")
    freed_excluded = freed.merge(exc[["SetupID_int", "FinalEvent"]], on="SetupID_int", how="inner")
    unmatched_cnt = int(len(freed) - len(freed_realized) - len(freed_excluded))

    return {
        "Candidate": cand_run["label"],
        "Matched_Raw_SignalIDs": int(len(joined)),
        "Unmatched_SignalIDs": 0,
        "SignalID_Identity_Verified": True,
        "Freed_Slot_Opened_Real_MT5": int(len(freed)),
        "Freed_Slot_Realized_Completed": int(len(freed_realized)),
        "Freed_Slot_Excluded_EOT_Or_Censored": int(len(freed_excluded)),
        "Freed_Slot_Unmatched_SetupIDs": unmatched_cnt,
        "Freed_Slot_Realized_Stops": int((freed_realized["FinalEvent"] == "STOP").sum()),
        "Freed_Slot_Realized_Net_USD": round(float(freed_realized["FinalProfit"].sum()), 2) if len(freed_realized) else 0.0,
    }


# ---------------------------------------------------------------------------
# Run Loader (with Unified 3-Table Forward Quarantine) & Core Metrics
# ---------------------------------------------------------------------------
def load_run_artifacts(
    run_dir: pathlib.Path,
    label: str,
    strict_p54_45: bool = True,
    cutoff: pd.Timestamp = COHORT_FORWARD_CUTOFF,
) -> dict:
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
    if gate_df["SignalDT"].isna().any():
        raise ValueError(f"[{label}] Found {int(gate_df['SignalDT'].isna().sum())} unparseable SignalTime rows!")
    gate_df["SignalYear"] = gate_df["SignalDT"].dt.year
    gate_df["SignalMonth"] = gate_df["SignalDT"].dt.to_period("M").astype(str)

    # [v4 FIX 3] Unified forward quarantine across ALL 3 tables BEFORE Cohort 3-way SetupID bijection
    part = partition_cohort_and_forward_tables(gate_df, labels_df, r35d_df, label, cutoff=cutoff)
    cohort_gate = part["cohort_gate"]
    cohort_labels_raw = part["cohort_labels_raw"]
    cohort_r35d = part["cohort_r35d"]
    bijection_audit = part["cohort_bijection"]
    forward_audit = part["forward_audit"]

    sid_map = cohort_gate.loc[
        cohort_gate["ExecutionStatus"] == "OPENED",
        ["SetupID", "SignalID_int", "SignalDT", "SignalYear", "SignalMonth", "Direction", "RSI_M5_Slope5", "GannAligned"],
    ].copy()
    sid_map["SetupID"] = pd.to_numeric(sid_map["SetupID"], errors="coerce").astype("Int64")
    lbl_work = cohort_labels_raw.copy()
    lbl_work["SetupID"] = pd.to_numeric(lbl_work["SetupID"], errors="coerce").astype("Int64")
    merged = lbl_work.merge(sid_map, on="SetupID", how="left", suffixes=("", "_Gate"))

    unmatched_label_signal_rows = int(merged["SignalDT"].isna().sum())
    cohort_labels = merged[merged["SignalDT"].notna()].copy()
    matured_df, excluded_df, censor_audit = partition_realized_vs_censored(cohort_labels)

    return {
        "label": label,
        "run_dir": str(run_dir),
        "schema_audit": schema_audit,
        "bijection_audit": bijection_audit,
        "forward_audit": forward_audit,
        "unmatched_label_signal_rows": unmatched_label_signal_rows,
        "censor_audit": censor_audit,
        "files": {
            "gate_csv": {"name": gate_csv.name, "sha256": sha256_file(gate_csv)},
            "labels_csv": {"name": labels_csv.name, "sha256": sha256_file(labels_csv)},
            "r35d_csv": {"name": r35d_csv.name, "sha256": sha256_file(r35d_csv)},
        },
        "log_meta": log_meta,
        "gate_df": cohort_gate,
        "labels_df": cohort_labels,
        "matured_df": matured_df,
        "excluded_df": excluded_df,
        "r35d_df": cohort_r35d,
    }


def compute_run_metrics(run: dict, initial_deposit: float = INITIAL_DEPOSIT_USD) -> dict:
    g = run["gate_df"]
    m = run["matured_df"]
    r35 = run["r35d_df"]
    ca = run["censor_audit"]
    ba = run["bijection_audit"]
    fa = run["forward_audit"]

    pnl = pd.to_numeric(m["FinalProfit"], errors="coerce").to_numpy(dtype=float)
    is_stop = (m["FinalEvent"] == "STOP").to_numpy()
    gp = float(pnl[pnl > 0].sum())
    gl = float((-pnl[pnl < 0]).sum())
    net = float(pnl.sum())
    pf = gp / gl if gl > 0 else float("inf")
    dd_info = compute_realized_maxdd(m, initial_deposit=initial_deposit)

    raw_n = len(g)
    nan_rsi = float(pd.to_numeric(g["RSI_M5_Slope5"], errors="coerce").isna().mean() * 100.0) if "RSI_M5_Slope5" in g else 100.0
    nan_gann = float(pd.to_numeric(g["GannAligned"], errors="coerce").isna().mean() * 100.0) if "GannAligned" in g else 100.0
    nan_di = float(pd.to_numeric(g["DI_AgainstCount"], errors="coerce").isna().mean() * 100.0) if "DI_AgainstCount" in g else 100.0

    min_mlvl_r35 = float(pd.to_numeric(r35["MinAccountMarginLevelPct"], errors="coerce").min()) if "MinAccountMarginLevelPct" in r35 else float("nan")
    min_mlvl_gate = float(pd.to_numeric(g["AccountMarginLevel"], errors="coerce").replace(0, np.nan).min()) if "AccountMarginLevel" in g else float("nan")
    max_step = pd.to_numeric(m["MaxStep"], errors="coerce").fillna(1)
    mae = pd.to_numeric(m["MAEMoney"], errors="coerce") if "MAEMoney" in m else pd.Series(dtype=float)
    mfe = pd.to_numeric(m["MFEMoney"], errors="coerce") if "MFEMoney" in m else pd.Series(dtype=float)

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
        "Forward_Quarantined_Raw_Signals": fa["forward_raw_signals"],
        "Forward_Quarantined_Opened_Setups": fa["forward_opened_setups"],
        "Forward_Quarantined_Labels_Rows": fa["forward_labels_rows"],
        "Forward_Quarantined_R35D_Rows": fa["forward_r35d_rows"],
        "Forward_Sample_Status": fa["forward_sample_status"],
        "Bypassed_Concurrency_Signals": int((g["GateDecision"] == "BYPASSED").sum()),
        "Filter_Rejected_Signals": int((g["GateDecision"] == "REJECT_FILTER").sum()),
        "Reject_Invalid_Signals": int((g["GateDecision"] == "REJECT_INVALID").sum()),
        "Stops": int(is_stop.sum()),
        "Stop_Rate_Pct": round(float(is_stop.mean() * 100.0), 4) if len(m) else 0.0,
        "Net_PnL_USD": round(net, 2),
        "Gross_Profit_USD": round(gp, 2),
        "Gross_Loss_USD": round(gl, 2),
        "Profit_Factor": round(pf, 6) if np.isfinite(pf) else None,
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
        "Bijection_3Way_OK": ba["bijection_3way_ok"],
        "Forward_Bijection_3Way_OK": fa["forward_3way_bijection_ok"],
        "Orphan_Setup_Count": (
            ba["orphan_opened_without_label"]
            + ba["orphan_label_without_opened"]
            + ba["orphan_opened_without_r35d"]
            + ba["orphan_r35d_without_opened"]
            + ba["non_opened_setup_ids_in_labels"]
            + run["unmatched_label_signal_rows"]
        ),
        "Schema_45Col_OK": run["schema_audit"]["has_all_p54_45_columns"],
    }


# ---------------------------------------------------------------------------
# Mandatory Fail-Closed Gates (with [v4 FIX 2] Explicit Environment Pinning)
# ---------------------------------------------------------------------------
def evaluate_gate1_environment_and_logs(
    runs: tuple[dict, dict, dict],
    expected_env: dict = EXPECTED_MT5_ENVIRONMENT,
) -> dict:
    """
    [v4 FIX 2] Gate 1: Explicit environment pinning (Broker, Build 6410, XAUUSD, M1, Real Ticks,
    Deposit, Leverage, Date Window, Release/non-Debug build) + Test Passed + zero fatal errors
    + exact 3-way tick/bar parity across all 3 runs.
    """
    per_run = {}
    failures: list[str] = []

    allow_debug = bool(expected_env.get("allow_debug_build", False))
    mod_sub = str(expected_env["modeling_mode_substr"]).lower()

    for r in runs:
        lbl = r["label"]
        lm = r["log_meta"]
        checks = {
            "test_passed": bool(lm.get("test_passed") is True),
            "thread_finished": bool(lm.get("thread_finished") is True),
            "zero_fatal_errors": (lm.get("fatal_error_mentions") == 0),
            "pinned_broker_server": (lm.get("broker_server") == expected_env["broker_server"]),
            "pinned_agent_build": (lm.get("agent_build") == expected_env["agent_build"]),
            "pinned_symbol": (lm.get("symbol") == expected_env["symbol"]),
            "pinned_period": (lm.get("period") == expected_env["period"]),
            "pinned_modeling_real_ticks": (mod_sub in str(lm.get("modeling_mode") or "").lower()),
            "pinned_deposit_and_currency": (
                lm.get("initial_deposit_usd") == expected_env["initial_deposit_usd"]
                and lm.get("deposit_currency") == expected_env["deposit_currency"]
            ),
            "pinned_leverage": (lm.get("leverage") == expected_env["leverage"]),
            "pinned_effective_start_time": (lm.get("effective_start_time") == expected_env["effective_start_time"]),
            "pinned_history_sync_range": (lm.get("history_sync_range") == expected_env["history_sync_range"]),
            "pinned_ticks_sync_range": (lm.get("ticks_sync_range") == expected_env["ticks_sync_range"]),
            "pinned_release_not_debug_build": (True if allow_debug else (lm.get("is_debug_build") is False)),
            "ticks_positive": (isinstance(lm.get("ticks_generated"), int) and lm["ticks_generated"] > 0),
            "bars_positive": (isinstance(lm.get("bars_generated"), int) and lm["bars_generated"] > 0),
        }
        for k, ok in checks.items():
            if not ok:
                failures.append(f"{lbl}:Gate1:{k}_FAILED")
        per_run[lbl] = {"pass": all(checks.values()), "checks": checks, "log_meta": lm}

    parity_fields = (
        "broker_server",
        "agent_build",
        "symbol",
        "period",
        "initial_deposit_usd",
        "leverage",
        "ticks_generated",
        "bars_generated",
        "effective_start_time",
        "history_sync_range",
        "ticks_sync_range",
    )
    cross_run_parity = {}
    for field in parity_fields:
        vals = {r["label"]: r["log_meta"].get(field) for r in runs}
        unique_vals = set(vals.values())
        ok = (len(unique_vals) == 1) and (None not in unique_vals)
        cross_run_parity[field] = {"values": vals, "pass": ok}
        if not ok:
            failures.append(f"CrossRunParity:{field}_MISMATCH({vals})")

    return {
        "gate1_pass": (len(failures) == 0),
        "pinned_expected_environment": expected_env,
        "failures": failures,
        "per_run": per_run,
        "cross_run_parity": cross_run_parity,
    }


def evaluate_t01_control_parity_gate(
    t01_metrics: dict,
    t01_log_meta: dict,
    ref: dict = PHASE51_T01_REF,
    tol: dict = T01_CONTROL_PARITY_TOLERANCES,
) -> dict:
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
    failures: list[str] = []
    for name, actual, expected, max_abs_tol in checks:
        if actual is None:
            passed = False
            diff = None
        else:
            diff = round(float(actual) - float(expected), 6)
            passed = abs(diff) <= float(max_abs_tol) + 1e-12
        if not passed:
            failures.append(f"Gate2:T01_Parity:{name}_FAILED(actual={actual},ref={expected},tol={max_abs_tol})")
        details[name] = {
            "actual": actual,
            "phase51_reference": expected,
            "diff": diff,
            "tolerance_abs": max_abs_tol,
            "pass": passed,
        }

    return {
        "gate2_t01_control_parity_pass": (len(failures) == 0),
        "failures": failures,
        "checks": details,
    }


def evaluate_gate3_integrity_and_orphans(runs: tuple[dict, dict, dict], metrics_list: list[dict]) -> dict:
    per_run = {}
    failures: list[str] = []

    for r, m in zip(runs, metrics_list):
        lbl = r["label"]
        ba = r["bijection_audit"]
        fa = r["forward_audit"]
        ca = r["censor_audit"]
        checks = {
            "schema_45_col_ok": bool(m["Schema_45Col_OK"]),
            "cohort_setupid_3way_bijection_ok": bool(ba["bijection_3way_ok"]),
            "forward_quarantine_3way_bijection_ok": bool(fa["forward_3way_bijection_ok"]),
            "zero_cohort_orphan_setups": (m["Orphan_Setup_Count"] == 0),
            "zero_missing_closedt_or_profit_on_tp_stop": bool(ca["realized_data_integrity_ok"]),
            "zero_nan_rsi_raw": (m["NaN_RSI_Raw_Pct"] == 0.0),
            "zero_nan_gann_raw": (m["NaN_Gann_Raw_Pct"] == 0.0),
            "zero_nan_di_raw": (m["NaN_DI_Raw_Pct"] == 0.0),
        }
        for k, ok in checks.items():
            if not ok:
                failures.append(f"{lbl}:Gate3:{k}_FAILED")
        per_run[lbl] = {
            "pass": all(checks.values()),
            "checks": checks,
            "cohort_bijection_audit": ba,
            "forward_quarantine_audit": fa,
            "censor_audit": ca,
        }

    return {
        "gate3_pass": (len(failures) == 0),
        "failures": failures,
        "per_run": per_run,
    }


def evaluate_gate4_signals_and_freed_slots(t01: dict, h5a: dict, h4a: dict) -> dict:
    failures: list[str] = []
    freed_rows = []

    for cand in (h5a, h4a):
        try:
            fs = compute_freed_slot_telemetry(t01, cand)
            freed_rows.append(fs)
            if fs["Unmatched_SignalIDs"] != 0 or not fs["SignalID_Identity_Verified"]:
                failures.append(f"{cand['label']}:Gate4:SignalID_Identity_FAILED")
            if fs["Freed_Slot_Unmatched_SetupIDs"] != 0:
                failures.append(
                    f"{cand['label']}:Gate4:Freed_Slot_Unmatched_SetupIDs={fs['Freed_Slot_Unmatched_SetupIDs']}"
                )
        except Exception as exc:
            failures.append(f"{cand['label']}:Gate4:{type(exc).__name__}:{exc}")

    return {
        "gate4_pass": (len(failures) == 0),
        "failures": failures,
        "freed_rows": freed_rows,
    }


# ---------------------------------------------------------------------------
# [v4 FIX 1] TRUE ATOMIC Fail-Closed Pipeline Controller
# ---------------------------------------------------------------------------
def _purge_final_comparison_outputs(out_dir: pathlib.Path) -> None:
    for fname in FINAL_COMPARISON_OUTPUTS:
        p = out_dir / fname
        if p.exists():
            p.unlink()


def _write_blocked_audit(out_dir: pathlib.Path, failed_gates: list[str], details: dict) -> pathlib.Path:
    _purge_final_comparison_outputs(out_dir)
    payload = {
        "validator_version": "v4_atomic_pinned_strict_fail_closed",
        "generated_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "overall_verdict": "FAIL_CLOSED_BLOCKED",
        "comparison_report_authorized": False,
        "live_approval": "NO_LIVE_APPROVAL",
        "failed_gates": failed_gates,
        "details": details,
    }
    target = out_dir / BLOCKED_AUDIT_FILE
    _atomic_write_bytes(target, json.dumps(payload, indent=2).encode("utf-8"))
    return target


def _df_to_csv_bytes(df: pd.DataFrame) -> bytes:
    buf = io.StringIO()
    df.to_csv(buf, index=False)
    return buf.getvalue().encode("utf-8")


def run_validation_pipeline(
    t01_dir: pathlib.Path,
    h5a_dir: pathlib.Path,
    h4a_dir: pathlib.Path,
    out_dir: pathlib.Path,
    *,
    boot_b: int = BOOT_B,
    block_lengths: list[int] | None = None,
    expected_env: dict = EXPECTED_MT5_ENVIRONMENT,
    t01_ref: dict = PHASE51_T01_REF,
    t01_tol: dict = T01_CONTROL_PARITY_TOLERANCES,
    cohort_start_ym: str = COHORT_START_YM,
    cohort_end_ym: str = COHORT_END_YM,
    holm_policy: str = HOLM_POLICY_CONSERVATIVE,
) -> tuple[int, dict]:
    """
    [v4 FIX 1] TRUE ATOMIC Phase 5.4 Fail-Closed Validation Pipeline:
      - Phase A (In-Memory Compute & Validate): Ingestion, Gates 1..4, ALL MBB computations,
        ALL Holm adjustments, and ALL CSV/JSON byte-buffer serializations happen BEFORE touching
        any final output file on disk.
      - On ANY gate failure OR exception at ANY stage (including MBB or Holm): purges any stale
        comparison files, writes ONLY `00_FAIL_CLOSED_AUDIT_BLOCKED.json`, and returns exit_code=1.
      - Phase B (Atomic Publish): ONLY after 100% of calculations and serializations succeed,
        atomically publishes all 4 final files via `_atomic_write_bytes` (`os.replace`) and removes
        any stale blocked audit file.
    """
    out_dir.mkdir(parents=True, exist_ok=True)
    _purge_final_comparison_outputs(out_dir)

    if block_lengths is None:
        block_lengths = list(BLOCK_LENGTHS)

    try:
        # Step 1: Load & strictly parse all 3 real MT5 runs
        t01 = load_run_artifacts(t01_dir, "P54_T01_CONTROL", strict_p54_45=True)
        h5a = load_run_artifacts(h5a_dir, "P54_H5A_DI_LE5", strict_p54_45=True)
        h4a = load_run_artifacts(h4a_dir, "P54_H4A_CONDGANN", strict_p54_45=True)
        summary_rows = [compute_run_metrics(r) for r in (t01, h5a, h4a)]

        # Step 2: Evaluate ALL 4 mandatory gates
        gate1 = evaluate_gate1_environment_and_logs((t01, h5a, h4a), expected_env=expected_env)
        gate2 = evaluate_t01_control_parity_gate(summary_rows[0], t01["log_meta"], ref=t01_ref, tol=t01_tol)
        gate3 = evaluate_gate3_integrity_and_orphans((t01, h5a, h4a), summary_rows)
        gate4 = evaluate_gate4_signals_and_freed_slots(t01, h5a, h4a)

        failed_gates: list[str] = []
        if not gate1["gate1_pass"]:
            failed_gates.extend(gate1["failures"])
        if not gate2["gate2_t01_control_parity_pass"]:
            failed_gates.extend(gate2["failures"])
        if not gate3["gate3_pass"]:
            failed_gates.extend(gate3["failures"])
        if not gate4["gate4_pass"]:
            failed_gates.extend(gate4["failures"])

        if failed_gates:
            diag = {
                "gate1_environment_and_logs": gate1,
                "gate2_t01_control_parity": gate2,
                "gate3_schema_bijection_orphans": gate3,
                "gate4_signals_and_freed_slots": gate4,
            }
            _write_blocked_audit(out_dir, failed_gates, diag)
            return 1, {"overall_verdict": "FAIL_CLOSED_BLOCKED", "comparison_report_authorized": False, "failed_gates": failed_gates}

        # Step 3: Compute ALL Circular MBB + Principled Holm adjustments IN MEMORY BEFORE writing ANY file!
        mbb_rows = []
        holm_family_summary = {}
        for L in block_lengths:
            block_batch = []
            for cand in (h5a, h4a):
                for metric in ("NetPnL", "Expectancy", "Stop_Rate", "PF"):
                    r = repaired_circular_mbb_pair(
                        cand["matured_df"],
                        t01["matured_df"],
                        metric,
                        L=L,
                        B=boot_b,
                        start_ym=cohort_start_ym,
                        end_ym=cohort_end_ym,
                    )
                    r["Comparison"] = f"{cand['label']}_vs_T01_CONTROL"
                    block_batch.append(r)

            h_res = holm_adjust_with_policy(
                [x["Raw_p_HallWilson_Centered"] for x in block_batch],
                policy=holm_policy,
            )
            holm_family_summary[f"L_{L}"] = {
                "policy": h_res["policy"],
                "M_planned": h_res["M_planned"],
                "M_estimable": h_res["M_estimable"],
                "M_not_estimable": h_res["M_not_estimable"],
            }
            for x, p_adj, st in zip(block_batch, h_res["adjusted_p"], h_res["statuses"]):
                x["Holm_Policy"] = h_res["policy"]
                x["Holm_Family_M_Planned"] = h_res["M_planned"]
                x["Holm_Family_M_Estimable"] = h_res["M_estimable"]
                x["Holm_Family_M_NotEstimable"] = h_res["M_not_estimable"]
                x["Holm_Status"] = st
                x["Holm_Adj_p"] = p_adj
                mbb_rows.append(x)

        # Step 4: Serialize ALL 4 deliverables into memory buffers BEFORE publishing ANY file
        audit_payload = {
            "validator_version": "v4_atomic_pinned_strict_fail_closed",
            "generated_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "overall_verdict": "ALL_GATES_PASSED_PENDING_HUMAN_REVIEW",
            "comparison_report_authorized": True,
            "live_approval": "NO_LIVE_APPROVAL",
            "gate1_environment_and_logs": gate1,
            "gate2_t01_control_parity": gate2,
            "gate3_schema_bijection_orphans": gate3,
            "gate4_signals_and_freed_slots": gate4,
            "gate5_holm_family_audit": holm_family_summary,
            "gate6_censor_and_forward_quarantine": {
                r["label"]: {"forward_audit": r["forward_audit"], "censor_audit": r["censor_audit"]}
                for r in (t01, h5a, h4a)
            },
            "input_artifact_hashes": {r["label"]: r["files"] for r in (t01, h5a, h4a)},
            "governance_note": "NO_LIVE_APPROVAL — Real MT5 validation results require full human governance sign-off before any paper/demo promotion.",
        }

        staged_bytes: dict[str, bytes] = {
            "01_p54_threeway_real_mt5_summary.csv": _df_to_csv_bytes(pd.DataFrame(summary_rows)),
            "02_p54_real_freed_slot_telemetry.csv": _df_to_csv_bytes(pd.DataFrame(gate4["freed_rows"])),
            "03_p54_repaired_mbb_inference.csv": _df_to_csv_bytes(pd.DataFrame(mbb_rows)),
            "04_p54_eight_gate_audit.json": json.dumps(audit_payload, indent=2).encode("utf-8"),
        }
    except Exception as exc:
        failed = [f"PIPELINE_STAGE_EXCEPTION:{type(exc).__name__}:{exc}"]
        _write_blocked_audit(out_dir, failed, {"exception_type": type(exc).__name__, "message": str(exc)})
        return 1, {"overall_verdict": "FAIL_CLOSED_BLOCKED", "comparison_report_authorized": False, "failed_gates": failed}

    # Step 5 (Atomic Publish): Commit all 4 pre-built buffers cleanly; roll back on any I/O error!
    try:
        for fname, data in staged_bytes.items():
            _atomic_write_bytes(out_dir / fname, data)
        blocked_path = out_dir / BLOCKED_AUDIT_FILE
        if blocked_path.exists():
            blocked_path.unlink()
    except Exception as exc:
        failed = [f"ATOMIC_PUBLISH_IO_ERROR:{type(exc).__name__}:{exc}"]
        _write_blocked_audit(out_dir, failed, {"exception_type": type(exc).__name__, "message": str(exc)})
        return 1, {"overall_verdict": "FAIL_CLOSED_BLOCKED", "comparison_report_authorized": False, "failed_gates": failed}

    return 0, audit_payload


def main() -> None:
    ap = argparse.ArgumentParser(description="FAM Phase 5.4 Real MT5 Output Validator (Audited v4 — Atomic, Pinned & Strictly Fail-Closed)")
    ap.add_argument("--t01-dir", type=pathlib.Path, help="Extracted real MT5 output dir for P54_T01_CONTROL")
    ap.add_argument("--h5a-dir", type=pathlib.Path, help="Extracted real MT5 output dir for P54_H5A_DI_LE5")
    ap.add_argument("--h4a-dir", type=pathlib.Path, help="Extracted real MT5 output dir for P54_H4A_CONDGANN")
    ap.add_argument("--out-dir", type=pathlib.Path, default=pathlib.Path("FAM_Phase_5_4_MT5_Validation/results_real_mt5"))
    ap.add_argument("--holm-policy", choices=VALID_HOLM_POLICIES, default=HOLM_POLICY_CONSERVATIVE)
    args = ap.parse_args()

    if not (args.t01_dir and args.h5a_dir and args.h4a_dir):
        print("ERROR: Real MT5 directories (--t01-dir, --h5a-dir, --h4a-dir) are REQUIRED. Never simulate real MT5 outputs!", file=sys.stderr)
        sys.exit(2)

    exit_code, result = run_validation_pipeline(
        args.t01_dir, args.h5a_dir, args.h4a_dir, args.out_dir, holm_policy=args.holm_policy
    )
    if exit_code != 0:
        print(f"[FAIL-CLOSED BLOCKED] Validation failed {len(result['failed_gates'])} gate(s); comparison report NOT authorized.", file=sys.stderr)
        for fg in result["failed_gates"][:20]:
            print(f"  - {fg}", file=sys.stderr)
        sys.exit(exit_code)

    print(f"[PASS] All mandatory Phase 5.4 v4 gates passed; outputs atomically published to {args.out_dir} (NO_LIVE_APPROVAL).")
    sys.exit(0)


if __name__ == "__main__":
    main()
