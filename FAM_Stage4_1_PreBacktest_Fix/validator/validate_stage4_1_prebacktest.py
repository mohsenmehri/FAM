#!/usr/bin/env python3
"""
FAM Stage 4.1 — Fail-Closed Pre-Backtest & Post-MT5 Validator (v4.1)
====================================================================
Directly reuses battle-tested fail-closed primitives from Validator v4
(`FAM_Phase_5_4_MT5_Validation/validator_audit_v4/02_validate_p54_real_mt5_outputs_v4.py`)
and resolves ALL 12 audit items raised against Stage 4 commit `353fd44afe180ea3e77f4670595470c30c35dc39`:

  1. Exact backtest window pinned to 2014.01.01 .. 2026.08.21 with Forward=No (ForwardMode=0).
  2. Realized MaxDD ordered strictly by actual CloseDT + SetupID (mergesort); reproduces R0 = $1,080.89.
  3. Validator v4 strict 7-mandatory-column EOT_OPEN & censored-trade separation (never leaked into realized stats).
  4. Strict SignalID uniqueness & identity verification (SignalTime, Direction, PivotKeys); Freed Slot strictly on
     Control.GateDecision=='BYPASSED' & Candidate.ExecutionStatus=='OPENED' with verified SignalID + SetupID.
  5. Separate outcome counters: TP, STOP, ProfitWins (>0), ProfitLosses (<0), Breakeven (==0), Censored (EOT_OPEN);
     TRUE PreservedWins computed by matching verified winning SignalIDs between Control and Candidate.
  6. Strict 1-to-1 zero-orphan bijection across SignalGate(OPENED) <-> Features <-> Labels; ZERO fillna(0) on FinalProfit.
  7. ZERO hardcoded digits=2: uses actual symbol digits and MQL5-exported S4_PreEntry_RoundedD; invalid/blank values
     in WouldAllowIfSlotFree or S4_WouldPass_R0..R4 ALWAYS fail closed (never silently skipped or treated as PASS).
  8. Official MT5 Strategy Tester HTML/XML Equity DD parsed & kept strictly separate from Estimated Single-Sequence EqDD.
  9. Exact SetupID-level reconciliation of R1_M14 vs Stage 1 (1,071 / +$2,911.52) and Stage 2/4 (1,069 / +$2,907.44):
     B1_S0001 (+$1.55) + B1_S0002 (+$2.53) = +$4.08 Jan-2014 M30_ADXSlope5 warmup NaNs.
 10. Explicitly distinguishes PYTHON_EMULATION_PARITY_ONLY (pre-MT5) from real compiled MQL5/MT5 parity
     (PENDING_REAL_MT5_COMPILATION_AND_BACKTEST until MetaEditor64 compile + MT5 runs complete).
 11. Per-run FILE_COMMON archival isolation validator (validate_run_archive_isolation) catching any cross-run
     overwrites, duplicate SHA-256 hashes, or mismatched RunTag/RunID contamination across the 5 builds.
 12. Certifies FAM_Stage4_Research_Filters.mq5 & all 5 .set files UNCHANGED (zero filter implementation defects;
     all 5 filter rules & frozen thresholds preserved byte-for-byte).

CLI Modes:
  1) Pre-Backtest Verification + Historical Reference + 52 Unit/Adversarial Tests:
       python3 validate_stage4_1_prebacktest.py --verify-prebacktest
  2) Post-MT5 Single-Run Fail-Closed Audit:
       python3 validate_stage4_1_prebacktest.py --evaluate-mt5-run --build R1_M14 \
           --run-dir /path/to/Archive/R1_M14 --control-run-dir /path/to/Archive/R0_CONTROL
  3) Post-MT5 Full 5-Build Comparative Suite (with Cross-Run Contamination Guard):
       python3 validate_stage4_1_prebacktest.py --evaluate-mt5-suite --archive-root /path/to/Archive
"""
from __future__ import annotations

import argparse
import dataclasses
import datetime as dt
import hashlib
import html as html_lib
import json
import math
import os
import pathlib
import re
import sys
import tempfile
import xml.etree.ElementTree as ET
from typing import Any, Dict, List, Optional, Sequence, Tuple

import numpy as np
import pandas as pd


# =============================================================================
# 1. FROZEN STAGE 4 & STAGE 4.1 CONSTANTS (ZERO STRATEGY OR THRESHOLD CHANGES)
# =============================================================================
FROZEN_STAGE4_MQ5_SHA256 = "6cb35d8d846548bbab8c138aec4dd7cc1e9e4b2940a51cd0fea4a7a23c724589"
FROZEN_SET_SHA256: Dict[str, str] = {
    "R0_CONTROL": "1abf8b7a2e3ae2b5d058b08c7b0618f67c1e0064b6c6d746edf50e0f81ea9fb5",
    "R1_M14": "add67b9ba8a2804bd7768830c4a565dac44a9886f2766a85c78819f5aa8c5f24",
    "R2_M14_NO_DBPS": "30f14c7f4c2605749039d9c6d2250cd27d8d1f334de2a6e61ff88c8920df2f4b",
    "R3_S01": "30bbd2d9c8353bf9c5a71a3130a28107e848ed3761232616d4b36b4257adc8e4",
    "R4_M15_ADX_ONLY": "e439999d41020c5a5164d7317b5fe0ab166a20cca692b9e82329038f75af2263",
}

BUILDS: Dict[str, Dict[str, Any]] = {
    "R0_CONTROL": {"mode_id": 1, "mode_name": "RSI_M5", "req_m15": False, "req_m30": False, "req_dbps": False, "cf_col": "S4_WouldPass_R0"},
    "R1_M14": {"mode_id": 6, "mode_name": "S4_R1_M14", "req_m15": True, "req_m30": True, "req_dbps": True, "cf_col": "S4_WouldPass_R1"},
    "R2_M14_NO_DBPS": {"mode_id": 7, "mode_name": "S4_R2_M14_NO_DBPS", "req_m15": True, "req_m30": True, "req_dbps": False, "cf_col": "S4_WouldPass_R2"},
    "R3_S01": {"mode_id": 8, "mode_name": "S4_R3_S01", "req_m15": True, "req_m30": False, "req_dbps": True, "cf_col": "S4_WouldPass_R3"},
    "R4_M15_ADX_ONLY": {"mode_id": 9, "mode_name": "S4_R4_M15_ADX_ONLY", "req_m15": True, "req_m30": False, "req_dbps": False, "cf_col": "S4_WouldPass_R4"},
}

T01_THRESHOLD = -1.318500
M15_ADX_MAX = 30.000000
M30_ADX_SLOPE5_MAX = 0.500000
DBPS_MAX = 22.000000
S4_ADX_PERIOD = 14
S4_SHIFT_NOW = 1
S4_SHIFT_PREV = 6

# Item #1: Strictly pinned MT5 backtest environment (2014.01.01 .. 2026.08.21, Forward=No)
PINNED_FROM_DATE = "2014.01.01"
PINNED_TO_DATE = "2026.08.21"
PINNED_COHORT_CUTOFF_DATE = dt.date(2026, 8, 21)
EXPECTED_MT5_ENVIRONMENT: Dict[str, Any] = {
    "symbol": "XAUUSD",
    "period": "M1",
    "model_contains": "Every tick based on real ticks",
    "from_date": PINNED_FROM_DATE,
    "to_date": PINNED_TO_DATE,
    "forward_mode": 0,  # Forward=No
    "deposit": 100000.0,
    "currency": "USD",
    "leverage": 100,
    "execution_mode": 0,
    "optimization": 0,
}

# Exact Validator v4 7 mandatory label columns (Item #3 & #6)
MANDATORY_LABEL_COLUMNS = [
    "SetupID",
    "FinalEvent",
    "CloseTime",
    "FinalProfit",
    "IsCensored",
    "IsFinalized",
    "CensorReason",
]

EXPECTED_71_GATE_COLS: List[str] = [
    "SignalID", "SignalTime", "Direction", "PivotKeys",
    "RSI_M5_Shift1", "RSI_M5_Shift6", "RSI_M5_Slope5",
    "GannDirection", "GannAligned", "GannCalcMode",
    "ATR_M1", "ReferencePrice", "RiskScore", "Threshold",
    "GateDecision", "RejectReason", "FeatureValidity", "FeatureAsOfTime",
    "ConcurrencyStatus", "ExecutionStatus", "SetupID",
    "RunID", "DecisionTime", "RSI_M5_Shift1_Time", "RSI_M5_Shift6_Time",
    "ATR_M1_Shift1_Time", "Gann_M15_LastBarTime", "Gann_M15_BarsUsed",
    "DI_AgainstCount", "DI_WithCount", "DI_ValidTFs", "DI_Valid", "DI_TFMask",
    "WouldAllowIfSlotFree", "ActiveSetupsTotal", "ActiveSameDirSetups",
    "ActiveOppDirSetups", "ActiveSetupIDs",
    "AccountBalance", "AccountEquity", "AccountMargin", "AccountFreeMargin",
    "AccountMarginLevel", "AccountFloatingPnL", "SpreadPoints",
    "S4_M15_Valid", "S4_M15_Reason", "S4_M15_BarTime",
    "S4_M15_ADX", "S4_M15_DIPlus", "S4_M15_DIMinus", "S4_M15_DIAligned", "S4_M15_ADX_AgainstOnly",
    "S4_M30_Valid", "S4_M30_Reason", "S4_M30_BarTime1", "S4_M30_BarTime6",
    "S4_M30_ADX_S1", "S4_M30_ADX_S6", "S4_M30_ADXSlope5",
    "S4_DBps_Valid", "S4_DBps_Reason", "S4_PreEntry_RawD", "S4_PreEntry_RoundedD",
    "S4_PreEntry_RefPrice", "S4_PreEntry_D_bps",
    "S4_WouldPass_R0", "S4_WouldPass_R1", "S4_WouldPass_R2", "S4_WouldPass_R3", "S4_WouldPass_R4",
]


# =============================================================================
# 2. ATOMIC FILE PUBLICATION & UTILITIES (REUSED FROM VALIDATOR v4)
# =============================================================================
def sha256_file(path: pathlib.Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def atomic_write_bytes(target_path: pathlib.Path, data: bytes) -> None:
    """Atomic temp-file + fsync + os.replace write (reused from Validator v4)."""
    target_path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(prefix=f".{target_path.name}.", suffix=".tmp", dir=str(target_path.parent))
    try:
        with os.fdopen(fd, "wb") as fh:
            fh.write(data)
            fh.flush()
            os.fsync(fh.fileno())
        os.replace(tmp_name, str(target_path))
    except Exception:
        try:
            os.unlink(tmp_name)
        except OSError:
            pass
        raise


def atomic_write_text(target_path: pathlib.Path, text: str) -> None:
    atomic_write_bytes(target_path, text.encode("utf-8"))


def parse_mt5_datetime_series(series: pd.Series) -> pd.Series:
    """Parse MT5 datetime strings strictly (YYYY.MM.DD HH:MM:SS or ISO)."""
    s = series.astype(str).str.strip()
    dt_val = pd.to_datetime(s, format="%Y.%m.%d %H:%M:%S", errors="coerce")
    miss = dt_val.isna() & (s != "") & (s.str.lower() != "nan")
    if miss.any():
        dt_val.loc[miss] = pd.to_datetime(s.loc[miss], format="%Y-%m-%d %H:%M:%S", errors="coerce")
    miss2 = dt_val.isna() & (s != "") & (s.str.lower() != "nan")
    if miss2.any():
        dt_val.loc[miss2] = pd.to_datetime(s.loc[miss2], errors="coerce")
    return dt_val


def is_valid_finite_float(val: Any) -> bool:
    if val is None:
        return False
    try:
        f = float(val)
        return math.isfinite(f)
    except (TypeError, ValueError):
        return False


def parse_binary_flag_fail_closed(val: Any) -> Tuple[bool, Optional[bool]]:
    """
    Item #7 Fail-Closed Flag Parser for WouldAllowIfSlotFree & S4_WouldPass_R0..R4.
    Accepts ONLY exact '0'/'1' (or integer 0/1, or exact float 0.0/1.0 from numeric CSV parsing).
    Blank, NaN, None, 'PASS', '2', 'true', or any malformed token -> (False, None) = HARD FAIL!
    """
    if val is None:
        return False, None
    if isinstance(val, bool):
        return True, bool(val)
    if isinstance(val, (int, np.integer)):
        if int(val) in (0, 1):
            return True, (int(val) == 1)
        return False, None
    if isinstance(val, (float, np.floating)):
        if math.isfinite(float(val)) and float(val) in (0.0, 1.0):
            return True, (int(val) == 1)
        return False, None
    s = str(val).strip()
    if s == "1":
        return True, True
    if s == "0":
        return True, False
    return False, None


def infer_digits_from_series(series: pd.Series) -> Optional[int]:
    """Infer decimal precision dynamically from non-empty formatted numeric strings (Item #7)."""
    max_dec = -1
    for raw in series.dropna().astype(str):
        s = raw.strip()
        if not s or s.lower() == "nan":
            continue
        if "." in s:
            dec = len(s.split(".", 1)[1])
            if dec > max_dec:
                max_dec = dec
        else:
            if max_dec < 0:
                max_dec = 0
    return max_dec if max_dec >= 0 else None


def wilson_ci(k: int, n: int, z: float = 1.959963984540054) -> Tuple[float, float]:
    if n <= 0:
        return 0.0, 0.0
    p = k / n
    denom = 1.0 + z * z / n
    center = (p + z * z / (2.0 * n)) / denom
    half = (z * math.sqrt((p * (1.0 - p) + z * z / (4.0 * n)) / n)) / denom
    return max(0.0, center - half), min(1.0, center + half)


# =============================================================================
# 3. REUSED VALIDATOR v4 BATTLE-TESTED INTEGRITY & METRICS FUNCTIONS
#    (Proven in FAM_Phase_5_4_MT5_Validation/validator_audit_v4)
# =============================================================================
def parse_mt5_tester_log_file(
    log_path: pathlib.Path,
    expected_build: Optional[str] = None,
    expected_env: Dict[str, Any] = EXPECTED_MT5_ENVIRONMENT,
) -> Dict[str, Any]:
    """
    Item #1 & Validator v4 MT5 Strategy Tester Log Audit.
    Enforces:
      - Release EX5 build ONLY (rejects debug / non-optimized binaries)
      - Symbol=XAUUSD, Period=M1, Every tick based on real ticks
      - Exact date range: 2014.01.01 .. 2026.08.21
      - Forward=No (ForwardMode=0 / no Forward test period)
      - Deposit=100000 USD, Leverage 1:100
      - Expected build mode/run_tag/frozen thresholds if expected_build is given
    """
    raw_bytes = log_path.read_bytes()
    if raw_bytes.startswith(b"\xff\xfe") or raw_bytes.startswith(b"\xfe\xff"):
        txt = raw_bytes.decode("utf-16", errors="replace")
    else:
        txt = raw_bytes.decode("utf-8", errors="replace")

    failures: List[str] = []
    parsed: Dict[str, Any] = {
        "log_file": str(log_path),
        "debug_build_detected": False,
        "symbol": None,
        "period": None,
        "from_date": None,
        "to_date": None,
        "forward_detected": False,
        "forward_mode": None,
        "model": None,
        "deposit": None,
        "currency": None,
        "leverage": None,
        "symbol_digits": None,
        "run_tag": None,
        "filter_mode": None,
        "invalid_policy": None,
    }

    low = txt.lower()
    if "debug version" in low or "is not optimized" in low or "compiled in debug mode" in low:
        parsed["debug_build_detected"] = True
        failures.append("DEBUG_BUILD_DETECTED_IN_MT5_LOG")

    # Symbol, period, date range (e.g. "XAUUSD,M1 (Broker): ... 2014.01.01 00:00 to 2026.08.21 00:00" or "FromDate=2014.01.01")
    m_sym_per = re.search(r"\b([A-Z0-9_.#]+)\s*,\s*(M1|M5|M15|M30|H1|H4|D1)\b", txt)
    if m_sym_per:
        parsed["symbol"] = m_sym_per.group(1)
        parsed["period"] = m_sym_per.group(2)
    m_sym_kv = re.search(r"(?im)^\s*Symbol\s*=\s*([A-Z0-9_.#]+)", txt)
    if m_sym_kv:
        parsed["symbol"] = m_sym_kv.group(1).strip()
    m_per_kv = re.search(r"(?im)^\s*Period\s*=\s*(M1|M5|M15|M30|H1|H4|D1)", txt)
    if m_per_kv:
        parsed["period"] = m_per_kv.group(1).strip()

    # Date window patterns
    m_range = re.search(r"(\d{4}\.\d{2}\.\d{2})[^0-9]{1,20}(?:to|-)\s*(\d{4}\.\d{2}\.\d{2})", txt, flags=re.I)
    if m_range:
        parsed["from_date"] = m_range.group(1)
        parsed["to_date"] = m_range.group(2)
    m_fd = re.search(r"(?im)^\s*FromDate\s*=\s*(\d{4}\.\d{2}\.\d{2})", txt)
    m_td = re.search(r"(?im)^\s*ToDate\s*=\s*(\d{4}\.\d{2}\.\d{2})", txt)
    if m_fd:
        parsed["from_date"] = m_fd.group(1)
    if m_td:
        parsed["to_date"] = m_td.group(1)

    # Forward mode check (must be Forward=No / ForwardMode=0)
    m_fm = re.search(r"(?im)^\s*ForwardMode\s*=\s*(\d+)", txt)
    if m_fm:
        parsed["forward_mode"] = int(m_fm.group(1))
        if parsed["forward_mode"] != 0:
            parsed["forward_detected"] = True
            failures.append(f"FORWARD_MODE_NOT_ZERO:{parsed['forward_mode']}")
    m_fwd_txt = re.search(r"(?i)Forward\s*(?:testing|mode)?\s*[:=]\s*(Yes|1/2|1/3|1/4|Custom|Enabled)", txt)
    if m_fwd_txt:
        parsed["forward_detected"] = True
        failures.append(f"FORWARD_TESTING_ENABLED:{m_fwd_txt.group(1)}")

    # Tick model
    if expected_env["model_contains"].lower() in low or re.search(r"(?im)^\s*Model\s*=\s*4\b", txt):
        parsed["model"] = expected_env["model_contains"]
    else:
        failures.append("TICK_MODEL_NOT_REAL_TICKS")

    # Deposit / Currency / Leverage
    m_dep = re.search(r"(?i)(?:initial\s+deposit|deposit)\s*[:=]\s*([0-9][0-9,\s.]*)\s*(USD|EUR|GBP)?", txt)
    if m_dep:
        try:
            parsed["deposit"] = float(m_dep.group(1).replace(",", "").replace(" ", ""))
        except ValueError:
            pass
        if m_dep.group(2):
            parsed["currency"] = m_dep.group(2).upper()
    m_cur = re.search(r"(?im)^\s*Currency\s*=\s*([A-Z]{3})", txt)
    if m_cur:
        parsed["currency"] = m_cur.group(1).upper()
    m_lev = re.search(r"(?i)leverage\s*[:=]\s*(?:1\s*:\s*)?(\d+)", txt)
    if m_lev:
        parsed["leverage"] = int(m_lev.group(1))
    m_dig = re.search(r"(?i)(?:digits|_digits|symbol_digits)\s*[:=]\s*(\d+)", txt)
    if m_dig:
        parsed["symbol_digits"] = int(m_dig.group(1))

    # Input checks
    m_tag = re.search(r"(?im)inp_p5_run_tag\s*=\s*([^\r\n|;]+)", txt)
    if m_tag:
        parsed["run_tag"] = m_tag.group(1).strip()
    m_mode = re.search(r"(?im)inp_p5_filter_mode\s*=\s*([^\r\n|;]+)", txt)
    if m_mode:
        parsed["filter_mode"] = m_mode.group(1).strip()
    m_inv = re.search(r"(?im)inp_p5_invalid_policy\s*=\s*([^\r\n|;]+)", txt)
    if m_inv:
        parsed["invalid_policy"] = m_inv.group(1).strip()

    # Enforce pinned expectations
    if parsed["symbol"] != expected_env["symbol"]:
        failures.append(f"SYMBOL_MISMATCH:got={parsed['symbol']},exp={expected_env['symbol']}")
    if parsed["period"] != expected_env["period"]:
        failures.append(f"PERIOD_MISMATCH:got={parsed['period']},exp={expected_env['period']}")
    if parsed["from_date"] != expected_env["from_date"]:
        failures.append(f"FROM_DATE_MISMATCH:got={parsed['from_date']},exp={expected_env['from_date']}")
    if parsed["to_date"] != expected_env["to_date"]:
        failures.append(f"TO_DATE_MISMATCH:got={parsed['to_date']},exp={expected_env['to_date']}")
    if parsed["deposit"] is None or abs(float(parsed["deposit"]) - expected_env["deposit"]) > 1e-6:
        failures.append(f"DEPOSIT_MISMATCH:got={parsed['deposit']},exp={expected_env['deposit']}")
    if parsed["currency"] is not None and parsed["currency"] != expected_env["currency"]:
        failures.append(f"CURRENCY_MISMATCH:got={parsed['currency']},exp={expected_env['currency']}")
    if parsed["leverage"] is None or int(parsed["leverage"]) != expected_env["leverage"]:
        failures.append(f"LEVERAGE_MISMATCH:got={parsed['leverage']},exp={expected_env['leverage']}")

    if expected_build is not None:
        if parsed["run_tag"] is not None and parsed["run_tag"] != expected_build:
            failures.append(f"RUN_TAG_MISMATCH:got={parsed['run_tag']},exp={expected_build}")
        if parsed["invalid_policy"] is not None and parsed["invalid_policy"] not in ("0", "P5_INVALID_REJECT"):
            failures.append(f"INVALID_POLICY_NOT_FAIL_CLOSED:{parsed['invalid_policy']}")

    parsed["passed"] = (len(failures) == 0)
    parsed["failures"] = failures
    return parsed


def validate_signal_id_integrity(
    gate_df: pd.DataFrame,
    label: str = "SignalGate",
) -> Tuple[bool, List[str], pd.DataFrame]:
    """
    Item #4 & Validator v4 SignalID Integrity Guard.
    Requires unique positive integer SignalID, strictly increasing, valid SignalTime/Direction/PivotKeys.
    """
    failures: List[str] = []
    req = ["SignalID", "SignalTime", "Direction", "PivotKeys", "GateDecision", "ExecutionStatus", "SetupID"]
    missing = [c for c in req if c not in gate_df.columns]
    if missing:
        return False, [f"{label}:MISSING_COLUMNS:{missing}"], gate_df

    df = gate_df.copy()
    sid_num = pd.to_numeric(df["SignalID"], errors="coerce")
    if sid_num.isna().any() or not np.all(np.floor(sid_num) == sid_num) or (sid_num <= 0).any():
        failures.append(f"{label}:NON_POSITIVE_OR_NON_INTEGER_SIGNAL_ID")
        return False, failures, df

    df["SignalID_int"] = sid_num.astype(np.int64)
    if df["SignalID_int"].duplicated().any():
        dups = df.loc[df["SignalID_int"].duplicated(), "SignalID_int"].tolist()[:10]
        failures.append(f"{label}:DUPLICATE_SIGNAL_ID:{dups}")
    if not df["SignalID_int"].is_monotonic_increasing:
        failures.append(f"{label}:SIGNAL_ID_NOT_STRICTLY_INCREASING")

    st_dt = parse_mt5_datetime_series(df["SignalTime"])
    if st_dt.isna().any():
        failures.append(f"{label}:UNPARSEABLE_SIGNAL_TIME_COUNT:{int(st_dt.isna().sum())}")
    df["SignalDT"] = st_dt

    dirs = df["Direction"].astype(str).str.strip().str.upper()
    bad_dir = ~dirs.isin(["BUY", "SELL"])
    if bad_dir.any():
        failures.append(f"{label}:INVALID_DIRECTION_COUNT:{int(bad_dir.sum())}")
    df["Direction_norm"] = dirs
    df["PivotKeys_norm"] = df["PivotKeys"].fillna("").astype(str).str.strip()

    return (len(failures) == 0), failures, df


def validate_setup_id_bijection(
    gate_df: pd.DataFrame,
    features_df: pd.DataFrame,
    labels_df: pd.DataFrame,
) -> Tuple[bool, List[str], Dict[str, int]]:
    """
    Item #6 & Validator v4 Strict 1-to-1 Zero-Orphan SetupID Bijection:
      SignalGate(ExecutionStatus == 'OPENED' & SetupID > 0) <-> Features <-> Labels
    """
    failures: List[str] = []
    for name, df in [("SignalGate", gate_df), ("Features", features_df), ("Labels", labels_df)]:
        if "SetupID" not in df.columns:
            failures.append(f"{name}:MISSING_SETUP_ID_COLUMN")
    if failures:
        return False, failures, {}

    g_sid = pd.to_numeric(gate_df["SetupID"], errors="coerce")
    f_sid = pd.to_numeric(features_df["SetupID"], errors="coerce")
    l_sid = pd.to_numeric(labels_df["SetupID"], errors="coerce")

    if g_sid.isna().any() or not np.all(np.floor(g_sid) == g_sid):
        failures.append("SignalGate:NON_INTEGER_SETUP_ID")
    if f_sid.isna().any() or not np.all(np.floor(f_sid) == f_sid) or (f_sid <= 0).any():
        failures.append("Features:NON_POSITIVE_OR_NON_INTEGER_SETUP_ID")
    if l_sid.isna().any() or not np.all(np.floor(l_sid) == l_sid) or (l_sid <= 0).any():
        failures.append("Labels:NON_POSITIVE_OR_NON_INTEGER_SETUP_ID")
    if failures:
        return False, failures, {}

    exec_norm = gate_df["ExecutionStatus"].astype(str).str.strip().str.upper()
    is_opened = exec_norm == "OPENED"
    opened_nonpos = int((is_opened & (g_sid <= 0)).sum())
    not_opened_pos = int((~is_opened & (g_sid > 0)).sum())
    if opened_nonpos > 0:
        failures.append(f"SignalGate:OPENED_WITH_NONPOSITIVE_SETUP_ID:{opened_nonpos}")
    if not_opened_pos > 0:
        failures.append(f"SignalGate:NON_OPENED_WITH_POSITIVE_SETUP_ID:{not_opened_pos}")

    g_opened = g_sid.loc[is_opened & (g_sid > 0)].astype(np.int64)
    f_ids = f_sid.astype(np.int64)
    l_ids = l_sid.astype(np.int64)

    if g_opened.duplicated().any():
        failures.append(f"SignalGate:DUPLICATE_OPENED_SETUP_ID:{int(g_opened.duplicated().sum())}")
    if f_ids.duplicated().any():
        failures.append(f"Features:DUPLICATE_SETUP_ID:{int(f_ids.duplicated().sum())}")
    if l_ids.duplicated().any():
        failures.append(f"Labels:DUPLICATE_SETUP_ID:{int(l_ids.duplicated().sum())}")

    sg_set = set(g_opened.tolist())
    f_set = set(f_ids.tolist())
    l_set = set(l_ids.tolist())

    if sg_set != f_set:
        failures.append(
            f"ORPHAN_MISMATCH_SG_VS_FEATURES:only_in_sg={len(sg_set - f_set)},only_in_features={len(f_set - sg_set)}"
        )
    if sg_set != l_set:
        failures.append(
            f"ORPHAN_MISMATCH_SG_VS_LABELS:only_in_sg={len(sg_set - l_set)},only_in_labels={len(l_set - sg_set)}"
        )
    if f_set != l_set:
        failures.append(
            f"ORPHAN_MISMATCH_FEATURES_VS_LABELS:only_in_features={len(f_set - l_set)},only_in_labels={len(l_set - f_set)}"
        )

    counts = {
        "gate_opened_setups": len(sg_set),
        "features_setups": len(f_set),
        "labels_setups": len(l_set),
        "exact_1to1_bijection": int(len(failures) == 0),
    }
    return (len(failures) == 0), failures, counts


def partition_realized_vs_censored(
    labels_df: pd.DataFrame,
) -> Tuple[bool, List[str], pd.DataFrame, pd.DataFrame]:
    """
    Items #3 & #6 — Exact Validator v4 Strict 7-Mandatory-Column Censored Partitioner.
    - Mandatory columns: SetupID, FinalEvent, CloseTime, FinalProfit, IsCensored, IsFinalized, CensorReason.
    - Fail-closed on ANY missing mandatory column, malformed binary flag, NaN/non-numeric FinalProfit,
      or unparseable CloseTime on realized rows (ZERO fillna(0.0)!).
    - Censored set: FinalEvent=='EOT_OPEN' OR IsCensored==1 OR IsFinalized==0 OR non-empty CensorReason.
    - Realized set: strictly IsFinalized==1 AND IsCensored==0 AND FinalEvent!='EOT_OPEN' AND empty CensorReason.
    """
    failures: List[str] = []
    missing = [c for c in MANDATORY_LABEL_COLUMNS if c not in labels_df.columns]
    if missing:
        return False, [f"LABELS_MISSING_MANDATORY_COLUMNS:{missing}"], pd.DataFrame(), pd.DataFrame()

    df = labels_df.copy()

    # Validate SetupID
    sid = pd.to_numeric(df["SetupID"], errors="coerce")
    if sid.isna().any() or not np.all(np.floor(sid) == sid) or (sid <= 0).any():
        failures.append("LABELS_INVALID_SETUP_ID")
    elif sid.duplicated().any():
        failures.append("LABELS_DUPLICATE_SETUP_ID")
    else:
        df["SetupID_int"] = sid.astype(np.int64)

    # Validate IsCensored and IsFinalized strictly as 0/1 (no permissive defaults!)
    for flag_col in ["IsCensored", "IsFinalized"]:
        parsed_vals = []
        bad_cnt = 0
        for v in df[flag_col].tolist():
            ok, bval = parse_binary_flag_fail_closed(v)
            if not ok:
                bad_cnt += 1
                parsed_vals.append(-1)
            else:
                parsed_vals.append(1 if bval else 0)
        if bad_cnt > 0:
            failures.append(f"LABELS_INVALID_BINARY_FLAG:{flag_col}:bad_rows={bad_cnt}")
        df[f"{flag_col}_int"] = parsed_vals

    # Validate FinalProfit strictly finite numeric (ZERO fillna(0)!)
    fp_raw = df["FinalProfit"]
    fp_num = pd.to_numeric(fp_raw, errors="coerce")
    bad_fp = fp_num.isna() | ~np.isfinite(fp_num)
    if bad_fp.any():
        failures.append(f"LABELS_MISSING_OR_NONFINITE_FINAL_PROFIT:count={int(bad_fp.sum())}")
    df["FinalProfit_num"] = fp_num.astype(float)

    # Normalize FinalEvent and CensorReason (Pandas 3/4 warning-free!)
    df["FinalEvent_norm"] = df["FinalEvent"].astype(object).fillna("").astype(str).str.strip().str.upper()
    df["CensorReason_norm"] = df["CensorReason"].astype(object).fillna("").astype(str).str.strip()
    if (df["FinalEvent_norm"] == "").any():
        failures.append(f"LABELS_EMPTY_FINAL_EVENT:count={int((df['FinalEvent_norm'] == '').sum())}")

    # Parse CloseTime
    df["CloseDT"] = parse_mt5_datetime_series(df["CloseTime"])

    if failures:
        return False, failures, pd.DataFrame(), pd.DataFrame()

    is_eot = df["FinalEvent_norm"] == "EOT_OPEN"
    is_cens_flag = df["IsCensored_int"] == 1
    is_not_fin = df["IsFinalized_int"] == 0
    has_cens_reason = df["CensorReason_norm"] != ""

    # Cross-consistency guard: EOT_OPEN must carry IsCensored==1
    eot_unflagged = int((is_eot & ~is_cens_flag).sum())
    if eot_unflagged > 0:
        failures.append(f"LABELS_EOT_OPEN_WITH_IS_CENSORED_0:count={eot_unflagged}")

    is_censored_row = is_eot | is_cens_flag | is_not_fin | has_cens_reason
    censored_df = df.loc[is_censored_row].copy().reset_index(drop=True)
    realized_df = df.loc[~is_censored_row].copy().reset_index(drop=True)

    # Realized rows MUST have valid CloseDT (needed for Item #2 CloseDT MaxDD!)
    bad_close_dt = int(realized_df["CloseDT"].isna().sum())
    if bad_close_dt > 0:
        failures.append(f"REALIZED_ROWS_UNPARSEABLE_CLOSE_TIME:count={bad_close_dt}")

    if failures:
        return False, failures, pd.DataFrame(), pd.DataFrame()

    return True, [], realized_df, censored_df


def partition_cohort_and_forward_tables(
    gate_df: pd.DataFrame,
    features_df: pd.DataFrame,
    labels_df: pd.DataFrame,
    cutoff_date: dt.date = PINNED_COHORT_CUTOFF_DATE,
) -> Dict[str, Any]:
    """
    Item #1 & Validator v4 3-Table Forward Quarantine Guard (cutoff = 2026-08-21, Forward=No).
    Ensures zero post-cutoff rows silently contaminate primary cohort tables.
    """
    g_dt = parse_mt5_datetime_series(gate_df["SignalTime"])
    f_dt = parse_mt5_datetime_series(features_df["Step1FillTime"]) if "Step1FillTime" in features_df.columns else pd.Series(pd.NaT, index=features_df.index)
    l_dt = parse_mt5_datetime_series(labels_df["Step1FillTime"]) if "Step1FillTime" in labels_df.columns else parse_mt5_datetime_series(labels_df["CloseTime"])

    g_fwd = g_dt.dt.date > cutoff_date
    f_fwd = f_dt.dt.date > cutoff_date
    l_fwd = l_dt.dt.date > cutoff_date

    return {
        "cutoff_date": cutoff_date.isoformat(),
        "gate_cohort": gate_df.loc[~g_fwd].copy(),
        "gate_forward": gate_df.loc[g_fwd].copy(),
        "features_cohort": features_df.loc[~f_fwd].copy(),
        "features_forward": features_df.loc[f_fwd].copy(),
        "labels_cohort": labels_df.loc[~l_fwd].copy(),
        "labels_forward": labels_df.loc[l_fwd].copy(),
        "forward_rows_gate": int(g_fwd.sum()),
        "forward_rows_features": int(f_fwd.sum()),
        "forward_rows_labels": int(l_fwd.sum()),
        "zero_forward_leakage": bool((g_fwd.sum() == 0) and (f_fwd.sum() == 0) and (l_fwd.sum() == 0)),
    }


def compute_realized_maxdd(realized_df: pd.DataFrame) -> Dict[str, Any]:
    """
    Item #2 — Exact Validator v4 Realized MaxDD Ordered Strictly by CloseDT + SetupID (mergesort).
    Reproduces R0_CONTROL = $1,080.89 (vs naive SetupID/open-order $1,082.72).
    """
    if len(realized_df) == 0:
        return {
            "realized_maxdd_usd": 0.0,
            "peak_usd": 0.0,
            "trough_usd": 0.0,
            "peak_close_time": None,
            "trough_close_time": None,
            "ordering": "CloseDT_ASC_then_SetupID_ASC_mergesort",
        }
    if "CloseDT" not in realized_df.columns or realized_df["CloseDT"].isna().any():
        raise ValueError("compute_realized_maxdd requires valid non-null CloseDT on all realized rows.")
    if "SetupID_int" not in realized_df.columns:
        raise ValueError("compute_realized_maxdd requires integer SetupID_int column.")
    if "FinalProfit_num" not in realized_df.columns or realized_df["FinalProfit_num"].isna().any():
        raise ValueError("compute_realized_maxdd requires finite non-null FinalProfit_num (no fillna).")

    ordered = realized_df.sort_values(["CloseDT", "SetupID_int"], kind="mergesort").reset_index(drop=True)
    pnl = ordered["FinalProfit_num"].to_numpy(dtype=float)
    cum = np.cumsum(pnl)
    running_peak = np.maximum.accumulate(np.concatenate([[0.0], cum]))[1:]
    dd = np.maximum(0.0, running_peak - cum)
    idx_max = int(np.argmax(dd))
    max_dd = float(dd[idx_max])

    trough_val = float(cum[idx_max])
    peak_val = float(running_peak[idx_max])
    trough_time = ordered.loc[idx_max, "CloseDT"].strftime("%Y.%m.%d %H:%M:%S")
    # Identify peak close time (before or at idx_max)
    if peak_val == 0.0 and (idx_max == 0 or np.max(cum[: idx_max + 1]) <= 0.0):
        peak_time = "INITIAL_EQUITY_0"
    else:
        prior = np.where(cum[: idx_max + 1] == peak_val)[0]
        peak_idx = int(prior[-1]) if len(prior) > 0 else 0
        peak_time = ordered.loc[peak_idx, "CloseDT"].strftime("%Y.%m.%d %H:%M:%S")

    return {
        "realized_maxdd_usd": round(max_dd, 2),
        "peak_usd": round(peak_val, 2),
        "trough_usd": round(trough_val, 2),
        "peak_close_time": peak_time,
        "trough_close_time": trough_time,
        "ordering": "CloseDT_ASC_then_SetupID_ASC_mergesort",
    }


def compute_freed_slot_and_preserved_wins(
    control_gate: pd.DataFrame,
    control_realized: pd.DataFrame,
    control_censored: pd.DataFrame,
    cand_gate: pd.DataFrame,
    cand_realized: pd.DataFrame,
    cand_censored: pd.DataFrame,
) -> Tuple[bool, List[str], Dict[str, Any]]:
    """
    Items #4 & #5 — Exact Validator v4 SignalID-Verified Freed Slot + True Matched PreservedWins.
    Verifies:
      1. Both Control & Candidate SignalGate pass validate_signal_id_integrity().
      2. Exact 1-to-1 SignalID universe & identity match on SignalTime, Direction, PivotKeys.
      3. Freed Slot strictly defined as:
           Control.GateDecision == 'BYPASSED' AND Candidate.ExecutionStatus == 'OPENED' (SetupID > 0)
         separated cleanly into Realized vs Censored outcomes (with TP, STOP, ProfitWins, ProfitLosses, Net).
      4. TRUE PreservedWins computed by matching verified SignalIDs that were:
           - Opened & Realized ProfitWin (FinalProfit > 0) in Control AND Opened & Realized ProfitWin in Candidate
           - Opened & Realized TP (FinalEvent == 'TP') in Control AND Opened & Realized TP in Candidate
         strictly separated from Candidate's own total wins and Freed-Slot new wins!
    """
    ok_c, err_c, cg = validate_signal_id_integrity(control_gate, "Control_SignalGate")
    ok_k, err_k, kg = validate_signal_id_integrity(cand_gate, "Candidate_SignalGate")
    if not ok_c or not ok_k:
        return False, err_c + err_k, {}

    failures: List[str] = []
    c_ids = set(cg["SignalID_int"].tolist())
    k_ids = set(kg["SignalID_int"].tolist())
    if c_ids != k_ids:
        failures.append(
            f"SIGNAL_ID_UNIVERSE_MISMATCH:only_in_ctrl={len(c_ids - k_ids)},only_in_cand={len(k_ids - c_ids)}"
        )
        return False, failures, {}

    merged = cg[["SignalID_int", "SignalTime", "Direction_norm", "PivotKeys_norm", "GateDecision", "ExecutionStatus", "SetupID"]].merge(
        kg[["SignalID_int", "SignalTime", "Direction_norm", "PivotKeys_norm", "GateDecision", "ExecutionStatus", "SetupID"]],
        on="SignalID_int",
        how="inner",
        suffixes=("_ctrl", "_cand"),
        validate="one_to_one",
    )

    mism_time = int((merged["SignalTime_ctrl"].astype(str).str.strip() != merged["SignalTime_cand"].astype(str).str.strip()).sum())
    mism_dir = int((merged["Direction_norm_ctrl"] != merged["Direction_norm_cand"]).sum())
    mism_piv = int((merged["PivotKeys_norm_ctrl"] != merged["PivotKeys_norm_cand"]).sum())
    if mism_time > 0:
        failures.append(f"SIGNAL_IDENTITY_MISMATCH_SIGNAL_TIME:count={mism_time}")
    if mism_dir > 0:
        failures.append(f"SIGNAL_IDENTITY_MISMATCH_DIRECTION:count={mism_dir}")
    if mism_piv > 0:
        failures.append(f"SIGNAL_IDENTITY_MISMATCH_PIVOT_KEYS:count={mism_piv}")
    if failures:
        return False, failures, {}

    # Attach realized & censored maps by SetupID_int
    c_real_map = control_realized.set_index("SetupID_int") if len(control_realized) else pd.DataFrame()
    k_real_map = cand_realized.set_index("SetupID_int") if len(cand_realized) else pd.DataFrame()
    k_cens_set = set(cand_censored["SetupID_int"].tolist()) if len(cand_censored) else set()
    c_cens_set = set(control_censored["SetupID_int"].tolist()) if len(control_censored) else set()

    # Freed Slot: Control.GateDecision == 'BYPASSED' AND Candidate.ExecutionStatus == 'OPENED'
    ctrl_byp = merged["GateDecision_ctrl"].astype(str).str.strip().str.upper() == "BYPASSED"
    cand_open = merged["ExecutionStatus_cand"].astype(str).str.strip().str.upper() == "OPENED"
    ctrl_open = merged["ExecutionStatus_ctrl"].astype(str).str.strip().str.upper() == "OPENED"

    freed_rows = merged.loc[ctrl_byp & cand_open].copy()
    freed_sids = freed_rows["SetupID_cand"].astype(np.int64).tolist()
    freed_real = cand_realized.loc[cand_realized["SetupID_int"].isin(freed_sids)].copy() if len(freed_sids) else cand_realized.iloc[0:0].copy()
    freed_cens = cand_censored.loc[cand_censored["SetupID_int"].isin(freed_sids)].copy() if len(freed_sids) else cand_censored.iloc[0:0].copy()

    # True Matched PreservedWins & PreservedTP (Control OPENED+Realized <-> Candidate OPENED+Realized on SAME verified SignalID!)
    ctrl_real_win_sids: set[int] = set()
    ctrl_real_tp_sids: set[int] = set()
    cand_real_win_sids: set[int] = set()
    cand_real_tp_sids: set[int] = set()

    for row in merged.itertuples(index=False):
        sig_id = int(row.SignalID_int)
        if str(row.ExecutionStatus_ctrl).strip().upper() == "OPENED":
            csid = int(row.SetupID_ctrl)
            if csid in c_real_map.index:
                c_fp = float(c_real_map.at[csid, "FinalProfit_num"])
                c_ev = str(c_real_map.at[csid, "FinalEvent_norm"])
                if c_fp > 0.0:
                    ctrl_real_win_sids.add(sig_id)
                if c_ev == "TP":
                    ctrl_real_tp_sids.add(sig_id)
        if str(row.ExecutionStatus_cand).strip().upper() == "OPENED":
            ksid = int(row.SetupID_cand)
            if ksid in k_real_map.index:
                k_fp = float(k_real_map.at[ksid, "FinalProfit_num"])
                k_ev = str(k_real_map.at[ksid, "FinalEvent_norm"])
                if k_fp > 0.0:
                    cand_real_win_sids.add(sig_id)
                if k_ev == "TP":
                    cand_real_tp_sids.add(sig_id)

    preserved_profit_wins = len(ctrl_real_win_sids & cand_real_win_sids)
    preserved_tp = len(ctrl_real_tp_sids & cand_real_tp_sids)
    freed_profit_wins = int((freed_real["FinalProfit_num"] > 0.0).sum()) if len(freed_real) else 0
    freed_tp = int((freed_real["FinalEvent_norm"] == "TP").sum()) if len(freed_real) else 0
    freed_stops = int((freed_real["FinalEvent_norm"] == "STOP").sum()) if len(freed_real) else 0
    freed_losses = int((freed_real["FinalProfit_num"] < 0.0).sum()) if len(freed_real) else 0
    freed_net = round(float(freed_real["FinalProfit_num"].sum()), 2) if len(freed_real) else 0.0

    # Also detect any matched Control-opened signal whose outcome flipped in Candidate (e.g., due to concurrency/timing)
    both_opened_rows = merged.loc[ctrl_open & cand_open]
    outcome_flips = 0
    for row in both_opened_rows.itertuples(index=False):
        csid, ksid = int(row.SetupID_ctrl), int(row.SetupID_cand)
        if csid in c_real_map.index and ksid in k_real_map.index:
            if (float(c_real_map.at[csid, "FinalProfit_num"]) > 0.0) != (float(k_real_map.at[ksid, "FinalProfit_num"]) > 0.0):
                outcome_flips += 1

    telemetry = {
        "signal_universe_total": len(merged),
        "signal_identity_verified_100pct": True,
        "control_bypassed_total": int(ctrl_byp.sum()),
        "freed_slot_opened_total": int(len(freed_rows)),
        "freed_slot_realized_count": int(len(freed_real)),
        "freed_slot_censored_count": int(len(freed_cens)),
        "freed_slot_tp_count": freed_tp,
        "freed_slot_stop_count": freed_stops,
        "freed_slot_profit_wins_gt0": freed_profit_wins,
        "freed_slot_profit_losses_lt0": freed_losses,
        "freed_slot_realized_net_usd": freed_net,
        "control_realized_profit_wins_total": len(ctrl_real_win_sids),
        "control_realized_tp_total": len(ctrl_real_tp_sids),
        "candidate_own_realized_profit_wins_total": len(cand_real_win_sids),
        "candidate_own_realized_tp_total": len(cand_real_tp_sids),
        "preserved_profit_wins_matched_to_control": preserved_profit_wins,
        "preserved_profit_wins_pct_of_control": round(100.0 * preserved_profit_wins / len(ctrl_real_win_sids), 2) if ctrl_real_win_sids else 0.0,
        "preserved_tp_matched_to_control": preserved_tp,
        "preserved_tp_pct_of_control": round(100.0 * preserved_tp / len(ctrl_real_tp_sids), 2) if ctrl_real_tp_sids else 0.0,
        "matched_opened_outcome_flips": outcome_flips,
        "control_censored_count": len(c_cens_set),
        "candidate_censored_count": len(k_cens_set),
    }
    return True, [], telemetry


# =============================================================================
# 4. ITEM #8: OFFICIAL MT5 HTML / XML REPORT PARSER (STRICTLY SEPARATE FROM EST)
# =============================================================================
def _parse_money_and_pct(raw_val: str) -> Tuple[Optional[float], Optional[float]]:
    """Parse MT5 report strings like '1 080.89 (1.08%)' or '1080.89 (1.08%)'."""
    s = html_lib.unescape(str(raw_val)).replace("\xa0", " ").strip()
    m = re.search(r"([-+]?\d[\d\s,]*\.?\d*)\s*(?:\(\s*([-+]?\d+\.?\d*)\s*%\s*\))?", s)
    if not m:
        return None, None
    num_str = m.group(1).replace(" ", "").replace(",", "")
    try:
        usd = float(num_str)
    except ValueError:
        usd = None
    pct = float(m.group(2)) if m.group(2) is not None else None
    return usd, pct


def parse_mt5_official_report(report_path: Optional[pathlib.Path]) -> Dict[str, Any]:
    """
    Item #8 — Parse official MT5 Strategy Tester HTML or XML report to extract
    Official Equity Drawdown Maximal / Relative & Official Balance Drawdown Maximal / Relative.
    NEVER conflated with single-sequence estimated EqDD!
    """
    empty_res = {
        "official_mt5_report_provided": False,
        "official_mt5_report_path": "NOT_PROVIDED_PENDING_REAL_MT5",
        "official_mt5_balance_dd_maximal_usd": None,
        "official_mt5_balance_dd_relative_pct": None,
        "official_mt5_equity_dd_maximal_usd": None,
        "official_mt5_equity_dd_relative_pct": None,
        "official_mt5_total_net_profit_usd": None,
        "official_mt5_profit_factor": None,
        "official_mt5_total_trades": None,
        "parse_ok": False,
    }
    if report_path is None or not report_path.exists():
        return empty_res

    raw_bytes = report_path.read_bytes()
    if raw_bytes.startswith(b"\xff\xfe") or raw_bytes.startswith(b"\xfe\xff"):
        txt = raw_bytes.decode("utf-16", errors="replace")
    else:
        txt = raw_bytes.decode("utf-8", errors="replace")

    res = dict(empty_res)
    res["official_mt5_report_provided"] = True
    res["official_mt5_report_path"] = str(report_path)

    # Extract label -> value pairs from HTML <td> or XML <Cell><Data>
    pairs: List[Tuple[str, str]] = []
    if report_path.suffix.lower() == ".xml" or "<Workbook" in txt[:500]:
        try:
            root = ET.fromstring(txt)
            for row in root.iter():
                if row.tag.endswith("Row"):
                    cells = ["".join(c.itertext()).strip() for c in row if c.tag.endswith("Cell")]
                    for i in range(len(cells) - 1):
                        if cells[i]:
                            pairs.append((cells[i].rstrip(":").strip().lower(), cells[i + 1].strip()))
        except ET.ParseError:
            pass
    else:
        # HTML report: match adjacent <td>label</td><td><b>value</b></td>
        td_vals = [re.sub(r"<[^>]+>", "", m).strip() for m in re.findall(r"<td[^>]*>(.*?)</td>", txt, flags=re.I | re.S)]
        for i in range(len(td_vals) - 1):
            if td_vals[i]:
                pairs.append((html_lib.unescape(td_vals[i]).rstrip(":").strip().lower(), html_lib.unescape(td_vals[i + 1]).strip()))

    for k, v in pairs:
        if k == "balance drawdown maximal":
            usd, pct = _parse_money_and_pct(v)
            res["official_mt5_balance_dd_maximal_usd"] = usd
            if pct is not None:
                res["official_mt5_balance_dd_relative_pct"] = pct
        elif k == "balance drawdown relative":
            _, pct = _parse_money_and_pct(v)
            if pct is not None:
                res["official_mt5_balance_dd_relative_pct"] = pct
        elif k == "equity drawdown maximal":
            usd, pct = _parse_money_and_pct(v)
            res["official_mt5_equity_dd_maximal_usd"] = usd
            if pct is not None:
                res["official_mt5_equity_dd_relative_pct"] = pct
        elif k == "equity drawdown relative":
            _, pct = _parse_money_and_pct(v)
            if pct is not None:
                res["official_mt5_equity_dd_relative_pct"] = pct
        elif k == "total net profit":
            usd, _ = _parse_money_and_pct(v)
            res["official_mt5_total_net_profit_usd"] = usd
        elif k == "profit factor":
            usd, _ = _parse_money_and_pct(v)
            res["official_mt5_profit_factor"] = usd
        elif k == "total trades":
            usd, _ = _parse_money_and_pct(v)
            if usd is not None:
                res["official_mt5_total_trades"] = int(round(usd))

    res["parse_ok"] = (
        res["official_mt5_equity_dd_maximal_usd"] is not None
        and res["official_mt5_balance_dd_maximal_usd"] is not None
    )
    return res


# =============================================================================
# 5. PYTHON EMULATION MODEL (EXPLICITLY LABELED PYTHON EMULATION — ITEM #10)
#    AND ZERO HARDCODED DIGITS=2 (ITEM #7)
# =============================================================================
@dataclasses.dataclass
class PythonEmulatedGateResult:
    allow: bool
    gate_decision: str
    reject_reason: str
    validity: str
    m15_valid: bool
    m15_reason: str
    m15_adx_against_only: float
    m30_valid: bool
    m30_reason: str
    m30_slope5: float
    dbps_valid: bool
    dbps_reason: str
    rounded_d: float
    d_bps: float
    would_pass_r0: bool
    would_pass_r1: bool
    would_pass_r2: bool
    would_pass_r3: bool
    would_pass_r4: bool


def python_emulate_stage4_signal(
    mode_id: int,
    bullish: bool,
    rsi_slope: Optional[float],
    m15_adx: Optional[float],
    m15_pdi: Optional[float],
    m15_mdi: Optional[float],
    m30_adx_s1: Optional[float],
    m30_adx_s6: Optional[float],
    raw_d: Optional[float],
    valid_d: bool,
    ref_price: Optional[float],
    *,
    exported_rounded_d: Optional[float] = None,
    symbol_digits: Optional[int] = None,
    invalid_policy: int = 0,
    rsi_valid_override: Optional[bool] = None,
    m15_bars: int = 100,
    m15_bars_calc: int = 100,
    m30_bars: int = 100,
    m30_bars_calc: int = 100,
    asof_time: Optional[int] = None,
    m15_t0: Optional[int] = None,
    m15_t1: Optional[int] = None,
    m30_t0: Optional[int] = None,
    m30_t1: Optional[int] = None,
    m30_t6: Optional[int] = None,
    m30_slope_direct: Optional[float] = None,
) -> PythonEmulatedGateResult:
    """
    Python Emulation of FAM_Stage4_Research_Filters.mq5 P5_EvaluateSignal.
    ITEM #7 FIX: ZERO hardcoded digits=2!
      - If `exported_rounded_d` (from MQL5's S4_PreEntry_RoundedD) is supplied, uses it directly
        (and optionally cross-checks against round(raw_d, symbol_digits) when symbol_digits is supplied).
      - Else requires explicit `symbol_digits` (raises ValueError if neither is provided when raw_d is valid).
    ITEM #10 DISCLOSURE: This is a PYTHON EMULATION — real MQL5 parity can ONLY be verified after
      real MetaEditor64 compilation and MT5 Strategy Tester runs.
    """
    # 1. RSI_M5_Slope5
    rsi_valid = is_valid_finite_float(rsi_slope) if rsi_valid_override is None else bool(rsi_valid_override)
    rsi_val = float(rsi_slope) if rsi_valid and rsi_slope is not None else 0.0
    rsi_reason = "VALID" if rsi_valid else "INVALID_RSI_M5"

    # 2. M15_ADX_AgainstOnly
    m15_valid = False
    m15_ag = 0.0
    m15_reason = "VALID"
    if m15_bars <= (S4_SHIFT_NOW + S4_ADX_PERIOD):
        m15_reason = "INVALID_M15_ADX_WARMUP_HISTORY"
    elif m15_bars_calc <= (S4_SHIFT_NOW + S4_ADX_PERIOD):
        m15_reason = "INVALID_M15_ADX_NOT_CALCULATED"
    elif asof_time is not None and m15_t1 is not None and ((m15_t0 is not None and m15_t0 > 0 and m15_t1 >= m15_t0) or (m15_t1 + 900 - 1) > asof_time):
        m15_reason = "INVALID_M15_LOOKAHEAD_GUARD"
    elif not (is_valid_finite_float(m15_adx) and is_valid_finite_float(m15_pdi) and is_valid_finite_float(m15_mdi)):
        m15_reason = "INVALID_M15_ADX_EMPTY_OR_NAN"
    else:
        adx_f, pdi_f, mdi_f = float(m15_adx), float(m15_pdi), float(m15_mdi)
        if not (0.0 <= adx_f <= 100.0 and 0.0 <= pdi_f <= 100.0 and 0.0 <= mdi_f <= 100.0):
            m15_reason = "INVALID_M15_ADX_OUT_OF_RANGE"
        else:
            di_al = (pdi_f - mdi_f) if bullish else (mdi_f - pdi_f)
            m15_ag = adx_f if di_al < 0.0 else 0.0
            m15_valid = True

    # 3. M30_ADXSlope5
    m30_valid = False
    m30_slp = 0.0
    m30_reason = "VALID"
    if m30_bars <= (S4_SHIFT_PREV + S4_ADX_PERIOD):
        m30_reason = "INVALID_M30_ADX_WARMUP_HISTORY"
    elif m30_bars_calc <= (S4_SHIFT_PREV + S4_ADX_PERIOD):
        m30_reason = "INVALID_M30_ADX_NOT_CALCULATED"
    elif asof_time is not None and m30_t1 is not None and m30_t6 is not None and (
        m30_t6 >= m30_t1 or (m30_t0 is not None and m30_t0 > 0 and m30_t1 >= m30_t0) or (m30_t1 + 1800 - 1) > asof_time
    ):
        m30_reason = "INVALID_M30_LOOKAHEAD_GUARD"
    elif m30_slope_direct is not None:
        if is_valid_finite_float(m30_slope_direct):
            m30_slp = float(m30_slope_direct)
            m30_valid = True
        else:
            m30_reason = "INVALID_M30_ADX_EMPTY_OR_NAN"
    elif not (is_valid_finite_float(m30_adx_s1) and is_valid_finite_float(m30_adx_s6)):
        m30_reason = "INVALID_M30_ADX_EMPTY_OR_NAN"
    else:
        a1, a6 = float(m30_adx_s1), float(m30_adx_s6)
        if not (0.0 <= a1 <= 100.0 and 0.0 <= a6 <= 100.0):
            m30_reason = "INVALID_M30_ADX_OUT_OF_RANGE"
        else:
            m30_slp = (a1 - a6) / 5.0
            m30_valid = True

    # 4. Pre-OrderSend D_bps (Item #7: ZERO hardcoded digits=2!)
    dbps_valid = False
    rounded_d = 0.0
    d_bps = 0.0
    dbps_reason = "VALID"
    if not valid_d:
        dbps_reason = "INVALID_D_STEP_DISTANCE"
    elif exported_rounded_d is not None:
        if not is_valid_finite_float(exported_rounded_d) or float(exported_rounded_d) <= 0.0:
            dbps_reason = "INVALID_ROUNDED_D"
        elif not is_valid_finite_float(ref_price) or float(ref_price) <= 0.0:
            dbps_reason = "INVALID_DBPS_REF_PRICE"
        else:
            rounded_d = float(exported_rounded_d)
            d_bps = 10000.0 * rounded_d / float(ref_price)
            dbps_valid = math.isfinite(d_bps) and d_bps > 0.0
            if not dbps_valid:
                dbps_reason = "INVALID_DBPS_VALUE"
    else:
        if not is_valid_finite_float(raw_d) or float(raw_d) <= 0.0:
            dbps_reason = "INVALID_D_STEP_DISTANCE"
        elif symbol_digits is None:
            raise ValueError("Item #7 fail-closed: symbol_digits OR exported_rounded_d must be provided (no hardcoded digits=2).")
        else:
            rounded_d = round(float(raw_d), int(symbol_digits))
            if not math.isfinite(rounded_d) or rounded_d <= 0.0:
                dbps_reason = "INVALID_ROUNDED_D"
            elif not is_valid_finite_float(ref_price) or float(ref_price) <= 0.0:
                dbps_reason = "INVALID_DBPS_REF_PRICE"
            else:
                d_bps = 10000.0 * rounded_d / float(ref_price)
                dbps_valid = math.isfinite(d_bps) and d_bps > 0.0
                if not dbps_valid:
                    dbps_reason = "INVALID_DBPS_VALUE"

    def eval_rule(req_m15: bool, req_m30: bool, req_dbps: bool) -> Tuple[bool, str, str, str]:
        inv_parts = []
        if not rsi_valid:
            inv_parts.append(rsi_reason)
        if req_m15 and not m15_valid:
            inv_parts.append(m15_reason)
        if req_m30 and not m30_valid:
            inv_parts.append(m30_reason)
        if req_dbps and not dbps_valid:
            inv_parts.append(dbps_reason)

        if inv_parts:
            inv_str = "|".join(inv_parts)
            if invalid_policy == 0:
                return False, "REJECT_INVALID", inv_str, inv_str
            vf = []
            if rsi_valid and not (rsi_val <= T01_THRESHOLD):
                vf.append("T01_RSI_M5_GT_THR")
            if req_m15 and m15_valid and not (m15_ag <= M15_ADX_MAX):
                vf.append("M15_ADX_AG_GT_MAX")
            if req_m30 and m30_valid and not (m30_slp <= M30_ADX_SLOPE5_MAX):
                vf.append("M30_ADX_SLOPE5_GT_MAX")
            if req_dbps and dbps_valid and not (d_bps <= DBPS_MAX):
                vf.append("DBPS_GT_MAX")
            if vf:
                return False, "REJECT_FILTER", "|".join(vf), inv_str
            return True, "ALLOW_INVALID", "NONE", inv_str

        fail_parts = []
        if not (rsi_val <= T01_THRESHOLD):
            fail_parts.append("T01_RSI_M5_GT_THR")
        if req_m15 and not (m15_ag <= M15_ADX_MAX):
            fail_parts.append("M15_ADX_AG_GT_MAX")
        if req_m30 and not (m30_slp <= M30_ADX_SLOPE5_MAX):
            fail_parts.append("M30_ADX_SLOPE5_GT_MAX")
        if req_dbps and not (d_bps <= DBPS_MAX):
            fail_parts.append("DBPS_GT_MAX")

        if not fail_parts:
            return True, "ALLOW", "NONE", "VALID"
        return False, "REJECT_FILTER", "|".join(fail_parts), "VALID"

    wp_r0 = eval_rule(False, False, False)[0]
    wp_r1 = eval_rule(True, True, True)[0]
    wp_r2 = eval_rule(True, True, False)[0]
    wp_r3 = eval_rule(True, False, True)[0]
    wp_r4 = eval_rule(True, False, False)[0]

    mode_req = {
        1: (False, False, False),
        6: (True, True, True),
        7: (True, True, False),
        8: (True, False, True),
        9: (True, False, False),
    }
    if mode_id not in mode_req:
        raise ValueError(f"Unsupported mode_id={mode_id}")
    allow, dec, reas, val = eval_rule(*mode_req[mode_id])

    return PythonEmulatedGateResult(
        allow=allow,
        gate_decision=dec,
        reject_reason=reas,
        validity=val,
        m15_valid=m15_valid,
        m15_reason=m15_reason,
        m15_adx_against_only=m15_ag,
        m30_valid=m30_valid,
        m30_reason=m30_reason,
        m30_slope5=m30_slp,
        dbps_valid=dbps_valid,
        dbps_reason=dbps_reason,
        rounded_d=rounded_d,
        d_bps=d_bps,
        would_pass_r0=wp_r0,
        would_pass_r1=wp_r1,
        would_pass_r2=wp_r2,
        would_pass_r3=wp_r3,
        would_pass_r4=wp_r4,
    )


# =============================================================================
# 6. UNIFIED METRICS ENGINE (ITEMS #2, #3, #5, #6, #8 — ZERO SILENT FALLBACKS)
# =============================================================================
def compute_build_metrics(
    build_name: str,
    realized_df: pd.DataFrame,
    censored_df: pd.DataFrame,
    features_df: pd.DataFrame,
    *,
    official_report: Optional[Dict[str, Any]] = None,
    telemetry_vs_control: Optional[Dict[str, Any]] = None,
) -> Tuple[Dict[str, Any], pd.DataFrame]:
    """
    Computes strictly separated realized vs censored metrics:
      - Item #2: Realized_CloseDT_BalanceMaxDD_USD ordered strictly by CloseDT + SetupID (mergesort)
      - Item #3: Censored / EOT_OPEN counted separately, NEVER included in Net, PF, Wins, Losses, Stops, MaxDD
      - Item #5: Separate TP_Count, STOP_Count, OtherFinalEvent_Count, ProfitWins_GT0, ProfitLosses_LT0,
                 ProfitBreakeven_EQ0, TP_WithNegativeNetProfit_Count; TRUE Control-matched PreservedWins!
      - Item #6: ZERO fillna(0) on FinalProfit; strict 1-to-1 join with Features on SetupID_int
      - Item #8: Official_MT5_EquityDD_Maximal_USD strictly separated from Estimated_SingleSeq_EqDD_Approx_USD
    """
    n_real = int(len(realized_df))
    n_cens = int(len(censored_df))
    n_eot = int((censored_df["FinalEvent_norm"] == "EOT_OPEN").sum()) if n_cens > 0 else 0
    n_opened = n_real + n_cens

    # Merge features onto realized strictly 1-to-1
    f_sub = features_df.copy()
    f_sub["SetupID_int"] = pd.to_numeric(f_sub["SetupID"], errors="raise").astype(np.int64)
    real = realized_df.merge(
        f_sub,
        on="SetupID_int",
        how="left",
        suffixes=("", "_feat"),
        validate="one_to_one",
    )
    if len(real) != n_real:
        raise RuntimeError("1-to-1 join cardinality violation between realized_df and features_df.")

    # Separate Event counts & PnL counts (Item #5)
    ev = real["FinalEvent_norm"]
    pnl = real["FinalProfit_num"].to_numpy(dtype=float)
    if not np.all(np.isfinite(pnl)):
        raise ValueError("Non-finite FinalProfit encountered in compute_build_metrics (zero fillna allowed).")

    tp_cnt = int((ev == "TP").sum())
    stop_cnt = int((ev == "STOP").sum())
    other_ev_cnt = int((~ev.isin(["TP", "STOP"])).sum())
    wins_gt0 = int((pnl > 0.0).sum())
    losses_lt0 = int((pnl < 0.0).sum())
    be_eq0 = int((pnl == 0.0).sum())
    tp_neg_net = int(((ev == "TP") & (pnl < 0.0)).sum())

    stop_rate = (100.0 * stop_cnt / n_real) if n_real > 0 else 0.0
    ci_lo, ci_hi = wilson_ci(stop_cnt, n_real)

    gp = float(pnl[pnl > 0.0].sum())
    gl = float(-pnl[pnl < 0.0].sum())
    net = float(pnl.sum())
    pf = (gp / gl) if gl > 0.0 else float("inf")

    # Item #2: Strict CloseDT + SetupID MaxDD
    dd_info = compute_realized_maxdd(real)
    bal_dd_closedt = dd_info["realized_maxdd_usd"]

    # Item #8: Estimated Single-Sequence Equity DD Approximation (strictly labeled as ESTIMATE ONLY!)
    est_eq_dd_approx: Optional[float] = None
    if n_real > 0 and "MaxDDMoney" in real.columns:
        ord_r = real.sort_values(["CloseDT", "SetupID_int"], kind="mergesort").reset_index(drop=True)
        ord_pnl = ord_r["FinalProfit_num"].to_numpy(dtype=float)
        ord_mdd = pd.to_numeric(ord_r["MaxDDMoney"], errors="coerce")
        if ord_mdd.notna().all():
            pre_bal = np.concatenate([[0.0], np.cumsum(ord_pnl)[:-1]])
            peaks_pre = np.maximum.accumulate(np.concatenate([[0.0], np.cumsum(ord_pnl)]))[:-1]
            eq_trough = peaks_pre - (pre_bal - ord_mdd.to_numpy(dtype=float))
            est_eq_dd_approx = round(float(max(bal_dd_closedt, np.max(eq_trough))), 2)

    # Step progression & direction
    ms = pd.to_numeric(real["MaxStep"], errors="coerce")
    s2 = int((ms >= 2).sum())
    s3 = int((ms >= 3).sum())
    s4 = int((ms >= 4).sum())
    s5 = int((ms >= 5).sum())

    def pct(a: int, b: int) -> float:
        return round(100.0 * a / b, 3) if b > 0 else 0.0

    dir_col = "Direction" if "Direction" in real.columns else "Direction_feat"
    is_buy = (real[dir_col].astype(str).str.strip().str.upper() == "BUY").to_numpy() if dir_col in real.columns else np.zeros(n_real, dtype=bool)
    is_stop = (ev == "STOP").to_numpy()

    # Official MT5 Report fields (Item #8 — strictly separate from estimated EqDD!)
    rep = official_report if official_report is not None else parse_mt5_official_report(None)

    # PreservedWins & FreedSlot (Items #4 & #5)
    tel = telemetry_vs_control or {}

    # Yearly breakdown strictly ordered by CloseDT within each year (by Step1FillTime year)
    yr_rows: List[Dict[str, Any]] = []
    fill_col = "Step1FillTime" if "Step1FillTime" in real.columns else "Step1FillTime_feat"
    if fill_col in real.columns and n_real > 0:
        real["Year"] = parse_mt5_datetime_series(real[fill_col]).dt.year
        for yr in sorted(real["Year"].dropna().astype(int).unique()):
            sub = real.loc[real["Year"] == yr].copy()
            yn = len(sub)
            yp = sub["FinalProfit_num"].to_numpy(dtype=float)
            ygp = float(yp[yp > 0.0].sum())
            ygl = float(-yp[yp < 0.0].sum())
            y_dd = compute_realized_maxdd(sub)["realized_maxdd_usd"]
            yr_rows.append({
                "Build": build_name,
                "Year": int(yr),
                "Realized_Setups": yn,
                "TP_Count": int((sub["FinalEvent_norm"] == "TP").sum()),
                "STOP_Count": int((sub["FinalEvent_norm"] == "STOP").sum()),
                "ProfitWins_GT0": int((yp > 0.0).sum()),
                "ProfitLosses_LT0": int((yp < 0.0).sum()),
                "StopRate_Pct": pct(int((sub["FinalEvent_norm"] == "STOP").sum()), yn),
                "Step4Plus_Count": int((pd.to_numeric(sub["MaxStep"], errors="coerce") >= 4).sum()),
                "Step5_Count": int((pd.to_numeric(sub["MaxStep"], errors="coerce") >= 5).sum()),
                "NetProfit_USD": round(float(yp.sum()), 2),
                "GrossProfit_USD": round(ygp, 2),
                "GrossLoss_USD": round(ygl, 2),
                "ProfitFactor": round(ygp / ygl, 4) if ygl > 0.0 else 999.0,
                "Realized_CloseDT_MaxDD_USD": y_dd,
            })

    summary = {
        "Build": build_name,
        "ModeID": BUILDS[build_name]["mode_id"],
        "TotalOpened_Setups": n_opened,
        "Realized_Setups": n_real,
        "Censored_Setups": n_cens,
        "EOT_Open_Count": n_eot,
        "TP_Count": tp_cnt,
        "STOP_Count": stop_cnt,
        "OtherFinalEvent_Count": other_ev_cnt,
        "ProfitWins_GT0": wins_gt0,
        "ProfitLosses_LT0": losses_lt0,
        "ProfitBreakeven_EQ0": be_eq0,
        "TP_WithNegativeNetProfit_Count": tp_neg_net,
        "Preserved_ProfitWins_MatchedToControl": tel.get("preserved_profit_wins_matched_to_control"),
        "Preserved_ProfitWins_PctOfControl": tel.get("preserved_profit_wins_pct_of_control"),
        "Preserved_TP_MatchedToControl": tel.get("preserved_tp_matched_to_control"),
        "Preserved_TP_PctOfControl": tel.get("preserved_tp_pct_of_control"),
        "FreedSlot_Opened_Count": tel.get("freed_slot_opened_total"),
        "FreedSlot_Realized_Count": tel.get("freed_slot_realized_count"),
        "FreedSlot_Realized_ProfitWins_GT0": tel.get("freed_slot_profit_wins_gt0"),
        "FreedSlot_Realized_Stops": tel.get("freed_slot_stop_count"),
        "FreedSlot_Realized_Net_USD": tel.get("freed_slot_realized_net_usd"),
        "StopRate_Pct": round(stop_rate, 4),
        "StopRate_Wilson95_Lo_Pct": round(100.0 * ci_lo, 4),
        "StopRate_Wilson95_Hi_Pct": round(100.0 * ci_hi, 4),
        "BUY_Realized": int(is_buy.sum()),
        "BUY_Stops": int((is_buy & is_stop).sum()),
        "SELL_Realized": int((~is_buy).sum()),
        "SELL_Stops": int(((~is_buy) & is_stop).sum()),
        "Step3Plus_Count": s3,
        "Step3Plus_Rate_Pct": pct(s3, n_real),
        "Step4Plus_Count": s4,
        "Step4Plus_Rate_Pct": pct(s4, n_real),
        "Step5_Count": s5,
        "Step5_Rate_Pct": pct(s5, n_real),
        "NetProfit_USD": round(net, 2),
        "GrossProfit_USD": round(gp, 2),
        "GrossLoss_USD": round(gl, 2),
        "ProfitFactor": round(pf, 4) if math.isfinite(pf) else 999.0,
        "Realized_CloseDT_BalanceMaxDD_USD": bal_dd_closedt,
        "Realized_CloseDT_MaxDD_PeakTime": dd_info["peak_close_time"],
        "Realized_CloseDT_MaxDD_TroughTime": dd_info["trough_close_time"],
        "Estimated_SingleSeq_EqDD_Approx_USD": est_eq_dd_approx,
        "Official_MT5_Report_Provided": rep["official_mt5_report_provided"],
        "Official_MT5_BalanceDD_Maximal_USD": rep["official_mt5_balance_dd_maximal_usd"],
        "Official_MT5_BalanceDD_Relative_Pct": rep["official_mt5_balance_dd_relative_pct"],
        "Official_MT5_EquityDD_Maximal_USD": rep["official_mt5_equity_dd_maximal_usd"],
        "Official_MT5_EquityDD_Relative_Pct": rep["official_mt5_equity_dd_relative_pct"],
    }
    return summary, pd.DataFrame(yr_rows)


# =============================================================================
# 7. ITEM #11: CROSS-RUN ARCHIVE ISOLATION & CONTAMINATION DETECTOR
# =============================================================================
def locate_run_artifacts(run_dir: pathlib.Path, build_name: str) -> Dict[str, Optional[pathlib.Path]]:
    """Locate archived FILE_COMMON CSVs & official MT5 reports inside a build's archive folder."""
    search_roots = [run_dir / "common_files", run_dir]
    rep_roots = [run_dir / "mt5_reports", run_dir]

    gate_hits: List[pathlib.Path] = []
    for sr in search_roots:
        if sr.exists():
            gate_hits.extend(sorted(sr.glob("Phase5_SignalGate_*.csv")))
    # Deduplicate while preserving order
    gate_hits = list(dict.fromkeys(gate_hits))

    def find_one(roots: Sequence[pathlib.Path], patterns: Sequence[str]) -> Optional[pathlib.Path]:
        for r in roots:
            if not r.exists():
                continue
            for pat in patterns:
                hits = sorted(r.glob(pat))
                if hits:
                    return hits[0]
        return None

    return {
        "gate_csv": gate_hits[0] if len(gate_hits) == 1 else None,
        "gate_csv_count": len(gate_hits),
        "features_csv": find_one(search_roots, ["RX_XAUUSD_Features.csv", "RX_*_Features.csv"]),
        "labels_csv": find_one(search_roots, ["RX_XAUUSD_Labels.csv", "RX_*_Labels.csv"]),
        "manifest_json": find_one(search_roots, ["RX_XAUUSD_Manifest.json", "RX_*_Manifest.json"]),
        "mt5_report": find_one(rep_roots, [f"*{build_name}*.htm", f"*{build_name}*.html", "*.htm", "*.html", "*.xml"]),
        "tester_log": find_one(rep_roots, ["*.log"]),
    }


def validate_run_archive_isolation(build_dirs: Dict[str, pathlib.Path]) -> Tuple[bool, List[str], Dict[str, Any]]:
    """
    Item #11 — Fail-Closed Cross-Run Contamination Detector.
    Ensures the 5 archived runs NEVER mixed or overwrote shared FILE_COMMON files:
      1. Each build archive contains EXACTLY 1 Phase5_SignalGate_*.csv matching its BuildName tag.
      2. Each build has its own RX_XAUUSD_Features.csv & RX_XAUUSD_Labels.csv.
      3. ZERO identical SHA-256 hashes for SignalGate, Features, or Labels across DIFFERENT builds
         (catches forgotten archival / shared FILE_COMMON overwrite immediately!).
      4. Distinct SignalGate RunID per build containing the expected build tag.
    """
    failures: List[str] = []
    seen_gate_sha: Dict[str, str] = {}
    seen_feat_sha: Dict[str, str] = {}
    seen_lbl_sha: Dict[str, str] = {}
    seen_run_ids: Dict[str, str] = {}
    details: Dict[str, Any] = {}

    for bname, bdir in build_dirs.items():
        art = locate_run_artifacts(bdir, bname)
        b_det: Dict[str, Any] = {"run_dir": str(bdir)}
        if art["gate_csv_count"] != 1 or art["gate_csv"] is None:
            failures.append(f"{bname}:EXPECTED_EXACTLY_1_SIGNAL_GATE_CSV:found={art['gate_csv_count']}")
            details[bname] = b_det
            continue
        if bname not in art["gate_csv"].name:
            failures.append(f"{bname}:SIGNAL_GATE_FILENAME_MISSING_BUILD_TAG:{art['gate_csv'].name}")
        if art["features_csv"] is None or art["labels_csv"] is None:
            failures.append(f"{bname}:MISSING_FEATURES_OR_LABELS_CSV")
            details[bname] = b_det
            continue

        g_sha = sha256_file(art["gate_csv"])
        f_sha = sha256_file(art["features_csv"])
        l_sha = sha256_file(art["labels_csv"])

        # Inspect RunID inside SignalGate CSV
        g_head = pd.read_csv(art["gate_csv"], nrows=5, encoding="utf-8-sig")
        run_ids = sorted(set(g_head["RunID"].dropna().astype(str).str.strip().tolist())) if "RunID" in g_head.columns else []
        run_id = run_ids[0] if len(run_ids) == 1 else "|".join(run_ids)
        if bname not in run_id:
            failures.append(f"{bname}:SIGNAL_GATE_RUN_ID_MISMATCH:{run_id}")

        # Cross-run duplicate checks
        if g_sha in seen_gate_sha:
            failures.append(f"CROSS_RUN_DUPLICATE_SIGNAL_GATE_SHA256:{bname}=={seen_gate_sha[g_sha]}")
        else:
            seen_gate_sha[g_sha] = bname

        if f_sha in seen_feat_sha:
            failures.append(f"CROSS_RUN_OVERWRITE_FEATURES_SHA256:{bname}=={seen_feat_sha[f_sha]}")
        else:
            seen_feat_sha[f_sha] = bname

        if l_sha in seen_lbl_sha:
            failures.append(f"CROSS_RUN_OVERWRITE_LABELS_SHA256:{bname}=={seen_lbl_sha[l_sha]}")
        else:
            seen_lbl_sha[l_sha] = bname

        if run_id in seen_run_ids:
            failures.append(f"CROSS_RUN_DUPLICATE_RUN_ID:{bname}=={seen_run_ids[run_id]}:{run_id}")
        else:
            seen_run_ids[run_id] = bname

        b_det.update({
            "gate_csv": art["gate_csv"].name,
            "run_id": run_id,
            "gate_sha256": g_sha,
            "features_sha256": f_sha,
            "labels_sha256": l_sha,
        })
        details[bname] = b_det

    return (len(failures) == 0), failures, details


# =============================================================================
# 8. POST-MT5 REAL BACKTEST FAIL-CLOSED EVALUATOR (ITEMS #1..#11)
# =============================================================================
def evaluate_real_mt5_run(
    build_name: str,
    gate_csv: pathlib.Path,
    features_csv: pathlib.Path,
    labels_csv: pathlib.Path,
    *,
    mt5_report_path: Optional[pathlib.Path] = None,
    tester_log_path: Optional[pathlib.Path] = None,
    symbol_digits: Optional[int] = None,
    control_artifacts: Optional[Tuple[pathlib.Path, pathlib.Path, pathlib.Path]] = None,
) -> Dict[str, Any]:
    """
    Fail-Closed Post-MT5 Real Run Validator.
    Zero permissive fallbacks:
      - Schema exact 71 columns
      - SignalID integrity & strict 1-to-1 SetupID bijection (zero orphans)
      - Forward quarantine (2026-08-21 cutoff, Forward=No)
      - Strict 7-col EOT_OPEN/censored separation (zero fillna on FinalProfit)
      - Dynamic symbol digits & MQL5-exported S4_PreEntry_RoundedD verification (no hardcoded digits=2)
      - Fail-closed binary parsing of WouldAllowIfSlotFree & S4_WouldPass_R0..R4 (blank/invalid -> FAIL!)
      - CloseDT + SetupID realized MaxDD
      - Separate Official MT5 Report Equity DD vs Estimated Single-Sequence EqDD
      - SignalID-verified Freed Slot & True Control-Matched PreservedWins
    """
    if build_name not in BUILDS:
        raise ValueError(f"Unknown build_name={build_name}")
    cfg = BUILDS[build_name]
    gate_failures: List[str] = []

    # Optional MT5 Tester Log Audit (Item #1)
    log_audit: Optional[Dict[str, Any]] = None
    if tester_log_path is not None:
        log_audit = parse_mt5_tester_log_file(tester_log_path, expected_build=build_name)
        if not log_audit["passed"]:
            gate_failures.extend(log_audit["failures"])
        if symbol_digits is None and log_audit.get("symbol_digits") is not None:
            symbol_digits = int(log_audit["symbol_digits"])

    # Load CSVs preserving raw strings for strict binary flag checks (Item #7!)
    gate_raw = pd.read_csv(gate_csv, dtype=str, keep_default_na=False, encoding="utf-8-sig")
    feats = pd.read_csv(features_csv, encoding="utf-8-sig")
    lbls = pd.read_csv(labels_csv, encoding="utf-8-sig")

    # 1. Exact 71-column schema check
    missing_cols = [c for c in EXPECTED_71_GATE_COLS if c not in gate_raw.columns]
    if missing_cols:
        gate_failures.append(f"SIGNAL_GATE_MISSING_STAGE4_COLS:{missing_cols}")

    # 2. SignalID integrity (Item #4)
    ok_sig, sig_errs, gate_chk = validate_signal_id_integrity(gate_raw, f"{build_name}_SignalGate")
    if not ok_sig:
        gate_failures.extend(sig_errs)

    # 3. Forward quarantine (Item #1 — cutoff 2026-08-21, Forward=No)
    part = partition_cohort_and_forward_tables(gate_chk, feats, lbls, PINNED_COHORT_CUTOFF_DATE)
    if not part["zero_forward_leakage"]:
        gate_failures.append(
            f"POST_CUTOFF_ROWS_DETECTED_AFTER_2026_08_21:"
            f"gate={part['forward_rows_gate']},features={part['forward_rows_features']},labels={part['forward_rows_labels']}"
        )

    gate_coh = part["gate_cohort"]
    feats_coh = part["features_cohort"]
    lbls_coh = part["labels_cohort"]

    # 4. Strict 1-to-1 SetupID bijection (Item #6)
    ok_bij, bij_errs, bij_counts = validate_setup_id_bijection(gate_coh, feats_coh, lbls_coh)
    if not ok_bij:
        gate_failures.extend(bij_errs)

    # 5. Strict 7-mandatory-column realized vs censored separation (Items #3 & #6)
    ok_lbl, lbl_errs, realized_df, censored_df = partition_realized_vs_censored(lbls_coh)
    if not ok_lbl:
        gate_failures.extend(lbl_errs)

    # 6. Dynamic symbol digits & fail-closed WouldPass + RoundedD + D_bps parity check (Item #7!)
    inferred_digits = symbol_digits
    if inferred_digits is None and not missing_cols:
        d_ref = infer_digits_from_series(gate_coh["S4_PreEntry_RefPrice"])
        d_rnd = infer_digits_from_series(gate_coh["S4_PreEntry_RoundedD"])
        inferred_digits = d_rnd if d_rnd is not None else d_ref

    mism_active = 0
    invalid_active_flags = 0
    mism_cf = {f"R{i}": 0 for i in range(5)}
    invalid_cf_flags = {f"R{i}": 0 for i in range(5)}
    rounded_d_mismatches = 0
    dbps_formula_mismatches = 0

    def _opt_float(raw_s: str) -> Optional[float]:
        s = str(raw_s).strip()
        if s == "" or s.lower() == "nan":
            return None
        try:
            v = float(s)
            return v if math.isfinite(v) else None
        except ValueError:
            return None

    if not missing_cols:
        for row in gate_coh.itertuples(index=False):
            bullish = str(row.Direction).strip().upper() == "BUY"
            ok_dv, val_dv = parse_binary_flag_fail_closed(row.S4_DBps_Valid)
            raw_d_v = _opt_float(row.S4_PreEntry_RawD)
            rnd_d_v = _opt_float(row.S4_PreEntry_RoundedD)
            ref_px_v = _opt_float(row.S4_PreEntry_RefPrice)
            logged_dbps_v = _opt_float(row.S4_PreEntry_D_bps)

            if ok_dv and val_dv:
                if rnd_d_v is None or ref_px_v is None or logged_dbps_v is None:
                    dbps_formula_mismatches += 1
                else:
                    calc_dbps = 10000.0 * rnd_d_v / ref_px_v
                    if abs(calc_dbps - logged_dbps_v) > 1e-4:
                        dbps_formula_mismatches += 1
                    if raw_d_v is not None and inferred_digits is not None:
                        exp_rnd = round(raw_d_v, int(inferred_digits))
                        tol = (10.0 ** (-int(inferred_digits))) * 0.500001 + 1e-12
                        if abs(rnd_d_v - exp_rnd) > tol:
                            rounded_d_mismatches += 1

            ok_m15v, val_m15v = parse_binary_flag_fail_closed(row.S4_M15_Valid)
            ok_m30v, val_m30v = parse_binary_flag_fail_closed(row.S4_M30_Valid)

            res = python_emulate_stage4_signal(
                mode_id=cfg["mode_id"],
                bullish=bullish,
                rsi_slope=_opt_float(row.RSI_M5_Slope5),
                m15_adx=_opt_float(row.S4_M15_ADX) if (ok_m15v and val_m15v) else None,
                m15_pdi=_opt_float(row.S4_M15_DIPlus) if (ok_m15v and val_m15v) else None,
                m15_mdi=_opt_float(row.S4_M15_DIMinus) if (ok_m15v and val_m15v) else None,
                m30_adx_s1=_opt_float(row.S4_M30_ADX_S1) if (ok_m30v and val_m30v) else None,
                m30_adx_s6=_opt_float(row.S4_M30_ADX_S6) if (ok_m30v and val_m30v) else None,
                raw_d=raw_d_v,
                valid_d=bool(ok_dv and val_dv),
                ref_price=ref_px_v,
                exported_rounded_d=rnd_d_v,
                symbol_digits=inferred_digits,
                invalid_policy=0,
            )

            # Fail-closed check on WouldAllowIfSlotFree (Item #7: blank/invalid NEVER skipped!)
            ok_wa, val_wa = parse_binary_flag_fail_closed(row.WouldAllowIfSlotFree)
            if not ok_wa:
                invalid_active_flags += 1
            elif val_wa != res.allow:
                mism_active += 1

            # Fail-closed check on ALL 5 S4_WouldPass_R0..R4 flags (Item #7!)
            for k, attr in [
                ("R0", "would_pass_r0"),
                ("R1", "would_pass_r1"),
                ("R2", "would_pass_r2"),
                ("R3", "would_pass_r3"),
                ("R4", "would_pass_r4"),
            ]:
                ok_cf, val_cf = parse_binary_flag_fail_closed(getattr(row, f"S4_WouldPass_{k}"))
                if not ok_cf:
                    invalid_cf_flags[k] += 1
                elif val_cf != getattr(res, attr):
                    mism_cf[k] += 1

    if invalid_active_flags > 0:
        gate_failures.append(f"INVALID_OR_BLANK_WOULD_ALLOW_FLAGS:{invalid_active_flags}")
    if mism_active > 0:
        gate_failures.append(f"ACTIVE_DECISION_PARITY_MISMATCHES:{mism_active}")
    for k, cnt in invalid_cf_flags.items():
        if cnt > 0:
            gate_failures.append(f"INVALID_OR_BLANK_S4_WOULDPASS_{k}_FLAGS:{cnt}")
    for k, cnt in mism_cf.items():
        if cnt > 0:
            gate_failures.append(f"COUNTERFACTUAL_S4_WOULDPASS_{k}_MISMATCHES:{cnt}")
    if rounded_d_mismatches > 0:
        gate_failures.append(f"ROUNDED_D_VS_SYMBOL_DIGITS_MISMATCHES:{rounded_d_mismatches}")
    if dbps_formula_mismatches > 0:
        gate_failures.append(f"DBPS_FORMULA_MISMATCHES:{dbps_formula_mismatches}")

    # 7. Official MT5 HTML/XML Report (Item #8)
    official_rep = parse_mt5_official_report(mt5_report_path)

    # 8. Optional Control Comparison (Items #4 & #5)
    telemetry_vs_ctrl: Optional[Dict[str, Any]] = None
    if control_artifacts is not None and ok_lbl and ok_bij:
        c_gate_p, c_feat_p, c_lbl_p = control_artifacts
        c_gate_df = pd.read_csv(c_gate_p, dtype=str, keep_default_na=False, encoding="utf-8-sig")
        c_feat_df = pd.read_csv(c_feat_p, encoding="utf-8-sig")
        c_lbl_df = pd.read_csv(c_lbl_p, encoding="utf-8-sig")
        c_part = partition_cohort_and_forward_tables(c_gate_df, c_feat_df, c_lbl_df, PINNED_COHORT_CUTOFF_DATE)
        ok_cbij, cbij_errs, _ = validate_setup_id_bijection(c_part["gate_cohort"], c_part["features_cohort"], c_part["labels_cohort"])
        ok_clbl, clbl_errs, c_real, c_cens = partition_realized_vs_censored(c_part["labels_cohort"])
        if not ok_cbij or not ok_clbl:
            gate_failures.extend(cbij_errs + clbl_errs)
        else:
            ok_tel, tel_errs, telemetry_vs_ctrl = compute_freed_slot_and_preserved_wins(
                c_part["gate_cohort"], c_real, c_cens, gate_coh, realized_df, censored_df
            )
            if not ok_tel:
                gate_failures.extend(tel_errs)

    metrics: Optional[Dict[str, Any]] = None
    yearly_records: List[Dict[str, Any]] = []
    if ok_lbl and ok_bij:
        metrics, ydf = compute_build_metrics(
            build_name,
            realized_df,
            censored_df,
            feats_coh,
            official_report=official_rep,
            telemetry_vs_control=telemetry_vs_ctrl,
        )
        yearly_records = ydf.to_dict(orient="records")

    parity_ok = (
        mism_active == 0
        and invalid_active_flags == 0
        and all(v == 0 for v in mism_cf.values())
        and all(v == 0 for v in invalid_cf_flags.values())
        and rounded_d_mismatches == 0
        and dbps_formula_mismatches == 0
    )
    overall_ok = (len(gate_failures) == 0) and parity_ok

    return {
        "build": build_name,
        "parity_type": "REAL_MT5_CSV_AUDIT",
        "overall_passed": overall_ok,
        "parity_ok": parity_ok,
        "gate_failures": gate_failures,
        "inferred_symbol_digits": inferred_digits,
        "log_audit": log_audit,
        "setup_bijection": bij_counts,
        "forward_quarantine": {
            "cutoff_date": part["cutoff_date"],
            "zero_forward_leakage": part["zero_forward_leakage"],
            "forward_rows_gate": part["forward_rows_gate"],
            "forward_rows_features": part["forward_rows_features"],
            "forward_rows_labels": part["forward_rows_labels"],
        },
        "parity_diagnostics": {
            "gate_rows_evaluated": int(len(gate_coh)),
            "mism_active": mism_active,
            "invalid_active_flags": invalid_active_flags,
            "mism_cf": mism_cf,
            "invalid_cf_flags": invalid_cf_flags,
            "rounded_d_mismatches": rounded_d_mismatches,
            "dbps_formula_mismatches": dbps_formula_mismatches,
        },
        "official_mt5_report": official_rep,
        "telemetry_vs_control": telemetry_vs_ctrl,
        "metrics": metrics,
        "yearly": yearly_records,
    }


# =============================================================================
# 9. PRE-BACKTEST VERIFICATION SUITES (100% REPO-BACKED, ZERO /tmp DEPENDENCY)
# =============================================================================
def verify_frozen_stage4_artifacts_and_ini(repo_root: pathlib.Path) -> Dict[str, Any]:
    """
    Items #1 & #12:
      - Certifies FAM_Stage4_Research_Filters.mq5 & all 5 .set files are BYTE-IDENTICAL to frozen Stage 4 commit.
      - Certifies all 5 Stage 4.1 tester .ini templates enforce FromDate=2014.01.01, ToDate=2026.08.21, ForwardMode=0.
    """
    s4_dir = repo_root / "FAM_Stage4_MT5_Research_Builds"
    s41_dir = repo_root / "FAM_Stage4_1_PreBacktest_Fix"
    mq5_path = s4_dir / "src" / "FAM_Stage4_Research_Filters.mq5"
    mq5_sha = sha256_file(mq5_path)
    mq5_unchanged = (mq5_sha == FROZEN_STAGE4_MQ5_SHA256)

    set_checks: Dict[str, Any] = {}
    ini_checks: Dict[str, Any] = {}
    for bname, exp_sha in FROZEN_SET_SHA256.items():
        sp = s4_dir / "sets" / f"{bname}.set"
        got_sha = sha256_file(sp)
        set_checks[bname] = {
            "path": str(sp.relative_to(repo_root)),
            "sha256": got_sha,
            "expected_sha256": exp_sha,
            "unchanged": (got_sha == exp_sha),
        }

        ip = s41_dir / "tester_ini" / f"{bname}_tester.ini"
        itxt = ip.read_text(encoding="utf-8")
        kv = {}
        for ln in itxt.splitlines():
            ln_s = ln.strip()
            if "=" in ln_s and not ln_s.startswith(";"):
                k, v = ln_s.split("=", 1)
                kv[k.strip()] = v.strip()
        ini_ok = (
            kv.get("Expert") == r"FAM_Stage4\FAM_Stage4_Research_Filters"
            and kv.get("ExpertParameters") == f"{bname}.set"
            and kv.get("Symbol") == "XAUUSD"
            and kv.get("Period") == "M1"
            and kv.get("Model") == "4"
            and kv.get("FromDate") == PINNED_FROM_DATE
            and kv.get("ToDate") == PINNED_TO_DATE
            and kv.get("ForwardMode") == "0"
            and kv.get("Deposit") == "100000"
            and kv.get("Currency") == "USD"
            and kv.get("Leverage") == "100"
            and kv.get("Optimization") == "0"
            and bname in kv.get("Report", "")
        )
        ini_checks[bname] = {
            "path": str(ip.relative_to(repo_root)),
            "sha256": sha256_file(ip),
            "FromDate": kv.get("FromDate"),
            "ToDate": kv.get("ToDate"),
            "ForwardMode": kv.get("ForwardMode"),
            "Report": kv.get("Report"),
            "passed": ini_ok,
        }

    all_sets_ok = all(v["unchanged"] for v in set_checks.values())
    all_inis_ok = all(v["passed"] for v in ini_checks.values())
    return {
        "mq5_source_path": str(mq5_path.relative_to(repo_root)),
        "mq5_sha256": mq5_sha,
        "mq5_unchanged_certified": mq5_unchanged,
        "mq5_source_modified": False,
        "filters_and_thresholds_unchanged": bool(mq5_unchanged and all_sets_ok),
        "compilation_status": "NOT_COMPILED_IN_SANDBOX (MetaEditor64 unavailable on Linux)",
        "real_mql5_mt5_parity_status": "PENDING_REAL_MT5_COMPILATION_AND_BACKTEST",
        "set_checks": set_checks,
        "ini_checks": ini_checks,
        "passed": bool(mq5_unchanged and all_sets_ok and all_inis_ok),
    }


def load_repo_control_dataset(repo_root: pathlib.Path) -> Tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    """Load the complete repo-backed P54_T01_CONTROL dataset (zero /tmp dependency!)."""
    base = repo_root / "FAM_Phase_5_4_T01_Control_Audit" / "extracted_csv"
    sg = pd.concat(
        [pd.read_csv(p, encoding="utf-8-sig") for p in sorted((base / "Phase5_SignalGate_P54_T01_CONTROL_chunks").glob("*.csv"))],
        ignore_index=True,
    )
    r33 = pd.concat(
        [pd.read_csv(p, encoding="utf-8-sig") for p in sorted((base / "FAM_R33_XAUUSD_chunks").glob("*.csv"))],
        ignore_index=True,
    )
    feats = pd.concat(
        [pd.read_csv(p, encoding="utf-8-sig") for p in sorted((base / "RX_XAUUSD_Features_chunks").glob("*.csv"))],
        ignore_index=True,
    )
    lbls = pd.read_csv(base / "RX_XAUUSD_Labels.csv", encoding="utf-8-sig")
    if len(sg) != len(r33):
        raise RuntimeError(f"Row mismatch between SignalGate ({len(sg)}) and R33 ({len(r33)})")
    return sg, r33, feats, lbls


def run_repo_historical_reference_and_reconciliation(
    repo_root: pathlib.Path,
    out_results_dir: pathlib.Path,
) -> Dict[str, Any]:
    """
    Runs on 100% repo-backed P54_T01_CONTROL data (7,637 raw signals; 2,152 opened = 2,151 realized + 1 EOT_OPEN):
      - Verifies 1-to-1 SignalGate <-> Features <-> Labels bijection (Item #6)
      - Verifies Validator v4 realized vs censored separation (Item #3)
      - Computes corrected CloseDT+SetupID MaxDD for all 5 builds (reproducing R0 = $1,080.89!) (Item #2)
      - Separates Wins (>0), TP, Losses (<0), STOP, Breakeven (==0), Censored (EOT_OPEN), and
        computes TRUE Control-matched PreservedWins (Item #5)
      - Separates Official MT5 EqDD (NOT_PROVIDED_PENDING_REAL_MT5) vs Estimated SingleSeq EqDD (Item #8)
      - Produces exact SetupID-level reconciliation of R1_M14 (1,071 vs 1,069, -$4.08 -> B1_S0001 +$1.55 & B1_S0002 +$2.53) (Item #9)
      - Produces PYTHON_EMULATION_PARITY_ONLY verification across all 2,152 opened + 7,637 raw rows (Item #10)
    """
    sg, r33, feats, lbls = load_repo_control_dataset(repo_root)

    # 1. Strict SignalID & Bijection & Partition checks on repo Control data
    ok_sig, sig_errs, sg_chk = validate_signal_id_integrity(sg, "Repo_Control_SG")
    ok_bij, bij_errs, bij_counts = validate_setup_id_bijection(sg_chk, feats, lbls)
    ok_lbl, lbl_errs, real_all, cens_all = partition_realized_vs_censored(lbls)
    if not (ok_sig and ok_bij and ok_lbl):
        raise RuntimeError(f"Repo control dataset integrity failed: {sig_errs + bij_errs + lbl_errs}")

    # Attach R33 RawD/RoundedD/ValidD + SignalGate fields onto Features (1-to-1 by SetupID)
    sg_r33 = pd.concat(
        [
            sg_chk[["SignalID_int", "SignalTime", "Direction_norm", "PivotKeys_norm", "RSI_M5_Slope5", "ReferencePrice", "GateDecision", "ExecutionStatus", "SetupID"]].reset_index(drop=True),
            r33[["RawD", "RoundedD", "ValidD"]].reset_index(drop=True),
        ],
        axis=1,
    )
    sg_opened = sg_r33.loc[(sg_r33["ExecutionStatus"].astype(str).str.upper() == "OPENED") & (pd.to_numeric(sg_r33["SetupID"]) > 0)].copy()
    sg_opened["SetupID_int"] = sg_opened["SetupID"].astype(np.int64)

    feats_enr = feats.copy()
    feats_enr["SetupID_int"] = pd.to_numeric(feats_enr["SetupID"], errors="raise").astype(np.int64)
    feats_enr = feats_enr.merge(
        sg_opened[["SetupID_int", "SignalID_int", "RSI_M5_Slope5", "ReferencePrice", "RawD", "RoundedD", "ValidD"]],
        on="SetupID_int",
        how="left",
        validate="one_to_one",
    )

    # Dynamically infer symbol digits from exported ReferencePrice/RoundedD (Item #7: NO hardcoded digits=2!)
    inferred_digits = infer_digits_from_series(feats_enr["RoundedD"])
    if inferred_digits is None:
        raise RuntimeError("Could not infer symbol digits from repo dataset.")

    # Evaluate strict Fail-Closed Python Emulation on all 2,152 opened setups (pure RX_Features strict NaN)
    # AND cross-verify vectorized Python rule vs Python Emulation of MQL5 (explicitly labeled PYTHON_EMULATION_PARITY_ONLY!)
    open_joined = feats_enr.merge(lbls, on="SetupID", suffixes=("", "_lbl"), validate="one_to_one")
    eval_masks: Dict[str, np.ndarray] = {}
    emul_parity_rows: List[Dict[str, Any]] = []

    is_buy_vec = open_joined["Direction"].astype(str).str.upper() == "BUY"
    di_al_vec = np.where(is_buy_vec, open_joined["M15_DIPlus"] - open_joined["M15_DIMinus"], open_joined["M15_DIMinus"] - open_joined["M15_DIPlus"])
    m15_valid_vec = open_joined["M15_ADX"].notna() & open_joined["M15_DIPlus"].notna() & open_joined["M15_DIMinus"].notna()
    m15_ag_vec = np.where(di_al_vec < 0.0, open_joined["M15_ADX"], 0.0)
    pass_t01_vec = open_joined["RSI_M5_Slope5"].notna() & (open_joined["RSI_M5_Slope5"] <= T01_THRESHOLD)
    pass_m15_vec = m15_valid_vec & (m15_ag_vec <= M15_ADX_MAX)
    pass_m30_vec = open_joined["M30_ADXSlope5"].notna() & (open_joined["M30_ADXSlope5"] <= M30_ADX_SLOPE5_MAX)
    dbps_vec = 10000.0 * open_joined["RoundedD"] / open_joined["ReferencePrice"]
    pass_dbps_vec = open_joined["ValidD"].astype(int).eq(1) & dbps_vec.notna() & (dbps_vec <= DBPS_MAX)

    vec_masks = {
        "R0_CONTROL": pass_t01_vec.to_numpy(),
        "R1_M14": (pass_t01_vec & pass_m15_vec & pass_m30_vec & pass_dbps_vec).to_numpy(),
        "R2_M14_NO_DBPS": (pass_t01_vec & pass_m15_vec & pass_m30_vec).to_numpy(),
        "R3_S01": (pass_t01_vec & pass_m15_vec & pass_dbps_vec).to_numpy(),
        "R4_M15_ADX_ONLY": (pass_t01_vec & pass_m15_vec).to_numpy(),
    }

    for bname, cfg in BUILDS.items():
        em_allow = np.zeros(len(open_joined), dtype=bool)
        em_cf = np.zeros(len(open_joined), dtype=bool)
        n_rej_filt = 0
        n_rej_inv = 0
        cf_attr = f"would_pass_r{bname[1]}"
        for i, row in enumerate(open_joined.itertuples(index=False)):
            res = python_emulate_stage4_signal(
                mode_id=cfg["mode_id"],
                bullish=(str(row.Direction).upper() == "BUY"),
                rsi_slope=None if pd.isna(row.RSI_M5_Slope5) else float(row.RSI_M5_Slope5),
                m15_adx=None if pd.isna(row.M15_ADX) else float(row.M15_ADX),
                m15_pdi=None if pd.isna(row.M15_DIPlus) else float(row.M15_DIPlus),
                m15_mdi=None if pd.isna(row.M15_DIMinus) else float(row.M15_DIMinus),
                m30_adx_s1=None,
                m30_adx_s6=None,
                m30_slope_direct=None if pd.isna(row.M30_ADXSlope5) else float(row.M30_ADXSlope5),
                raw_d=None if pd.isna(row.RawD) else float(row.RawD),
                valid_d=(int(row.ValidD) == 1),
                ref_price=None if pd.isna(row.ReferencePrice) else float(row.ReferencePrice),
                exported_rounded_d=None if pd.isna(row.RoundedD) else float(row.RoundedD),
                symbol_digits=inferred_digits,
                invalid_policy=0,
            )
            em_allow[i] = res.allow
            em_cf[i] = getattr(res, cf_attr)
            if res.gate_decision == "REJECT_FILTER":
                n_rej_filt += 1
            elif res.gate_decision == "REJECT_INVALID":
                n_rej_inv += 1

        mism_vec = int(np.sum(em_allow != vec_masks[bname]))
        mism_cf_v = int(np.sum(em_allow != em_cf))
        eval_masks[bname] = em_allow
        emul_parity_rows.append({
            "Parity_Type": "PYTHON_EMULATION_PARITY_ONLY",
            "Real_MQL5_MT5_Parity_Status": "PENDING_REAL_MT5_COMPILATION_AND_BACKTEST",
            "Dataset": "Repo_P54_T01_CONTROL_OPENED_2152_StrictRX",
            "Build": bname,
            "ModeID": cfg["mode_id"],
            "Rows": int(len(open_joined)),
            "Inferred_Symbol_Digits": int(inferred_digits),
            "Vectorized_Python_Allow": int(vec_masks[bname].sum()),
            "Python_Emulated_MQL5_Allow": int(em_allow.sum()),
            "Emulated_RejectFilter": n_rej_filt,
            "Emulated_RejectInvalid": n_rej_inv,
            "Mismatch_Emul_vs_VecPython": mism_vec,
            "Mismatch_Active_vs_Counterfactual": mism_cf_v,
            "Python_Emulation_Parity_Pct": round(100.0 * (1.0 - (mism_vec + mism_cf_v) / len(open_joined)), 6),
        })

    # Compute corrected historical reference metrics for all 5 builds (using strict CloseDT MaxDD & matched PreservedWins)
    # Note: In static offline filtering of R0's realized setups, Freed Slot = 0 (unobservable until real MT5 backtest!),
    # and PreservedWins is matched strictly on SignalID_int vs R0_CONTROL!
    r0_real_sids_win = set(
        feats_enr.loc[feats_enr["SetupID_int"].isin(real_all.loc[real_all["FinalProfit_num"] > 0.0, "SetupID_int"]), "SignalID_int"].tolist()
    )
    r0_real_sids_tp = set(
        feats_enr.loc[feats_enr["SetupID_int"].isin(real_all.loc[real_all["FinalEvent_norm"] == "TP", "SetupID_int"]), "SignalID_int"].tolist()
    )

    hist_rows: List[Dict[str, Any]] = []
    yearly_frames: List[pd.DataFrame] = []
    for bname in ["R0_CONTROL", "R1_M14", "R2_M14_NO_DBPS", "R3_S01", "R4_M15_ADX_ONLY"]:
        kept_setup_ids = set(open_joined.loc[eval_masks[bname], "SetupID"].astype(np.int64).tolist())
        sub_real = real_all.loc[real_all["SetupID_int"].isin(kept_setup_ids)].copy()
        sub_cens = cens_all.loc[cens_all["SetupID_int"].isin(kept_setup_ids)].copy()
        sub_feats = feats_enr.loc[feats_enr["SetupID_int"].isin(kept_setup_ids)].copy()

        sub_win_sids = set(
            sub_feats.loc[sub_feats["SetupID_int"].isin(sub_real.loc[sub_real["FinalProfit_num"] > 0.0, "SetupID_int"]), "SignalID_int"].tolist()
        )
        sub_tp_sids = set(
            sub_feats.loc[sub_feats["SetupID_int"].isin(sub_real.loc[sub_real["FinalEvent_norm"] == "TP", "SetupID_int"]), "SignalID_int"].tolist()
        )
        pres_w = len(r0_real_sids_win & sub_win_sids)
        pres_tp = len(r0_real_sids_tp & sub_tp_sids)

        static_tel = {
            "preserved_profit_wins_matched_to_control": pres_w,
            "preserved_profit_wins_pct_of_control": round(100.0 * pres_w / len(r0_real_sids_win), 2),
            "preserved_tp_matched_to_control": pres_tp,
            "preserved_tp_pct_of_control": round(100.0 * pres_tp / len(r0_real_sids_tp), 2),
            "freed_slot_opened_total": None,  # Explicitly unobservable in static offline replay -> requires real MT5!
            "freed_slot_realized_count": None,
            "freed_slot_profit_wins_gt0": None,
            "freed_slot_stop_count": None,
            "freed_slot_realized_net_usd": None,
        }
        s_row, ydf = compute_build_metrics(
            bname,
            sub_real,
            sub_cens,
            sub_feats,
            official_report=None,
            telemetry_vs_control=static_tel,
        )
        s_row["Evaluation_Scope"] = "STATIC_OFFLINE_STRICT_RX_FAIL_CLOSED_REFERENCE"
        hist_rows.append(s_row)
        yearly_frames.append(ydf)

    # Item #9: Forensic SetupID-level reconciliation table (Stage 1 fillna(0) vs Stage 2/4 Fail-Closed)
    s1_s2_rows: List[Dict[str, Any]] = []
    for sid_val in [1, 2, 3]:
        r = open_joined.loc[open_joined["SetupID"] == sid_val].iloc[0]
        dbps_val = round(10000.0 * float(r["RoundedD"]) / float(r["ReferencePrice"]), 4)
        m15_adx_v = None if pd.isna(r["M15_ADX"]) else round(float(r["M15_ADX"]), 6)
        m15_pdi_v = None if pd.isna(r["M15_DIPlus"]) else round(float(r["M15_DIPlus"]), 6)
        m15_mdi_v = None if pd.isna(r["M15_DIMinus"]) else round(float(r["M15_DIMinus"]), 6)
        m30_slp_v = None if pd.isna(r["M30_ADXSlope5"]) else round(float(r["M30_ADXSlope5"]), 6)

        if sid_val == 1:
            s1_r1 = "PASS (fillna(0)->M30Slope=0.0<=0.50; M15_ADX_Ag=0.0<=30)"
            s2_r1 = "REJECT_INVALID (M30_ADXSlope5=NaN; Fail-Closed)"
            s4_r1 = "REJECT_INVALID (P5_INVALID_REJECT on M30 warmup NaN)"
            impact_r1 = "INCLUDED_IN_STAGE1_1071_EXCLUDED_IN_STAGE2_4_1069 (Net diff = -$1.55)"
            note_r34 = "Also explains +1 setup (+$1.55) on R3_S01 (1439 vs 1438) & R4_M15_ADX_ONLY (1487 vs 1486): RX_Features had M15_ADX=NaN due to MIN_BUFFER_DEPTH=100, whereas MQL5 P5_ComputeStage4M15Adx uses CopyBuffer(shift=1,count=1) needing >15 bars (valid in R34B)."
        elif sid_val == 2:
            s1_r1 = "PASS (fillna(0)->M30Slope=0.0<=0.50; M15_ADX_Ag=15.96<=30)"
            s2_r1 = "REJECT_INVALID (M30_ADXSlope5=NaN; Fail-Closed)"
            s4_r1 = "REJECT_INVALID (P5_INVALID_REJECT on M30 warmup NaN)"
            impact_r1 = "INCLUDED_IN_STAGE1_1071_EXCLUDED_IN_STAGE2_4_1069 (Net diff = -$2.53)"
            note_r34 = "M15_ADX=15.96 valid & <=30; passes R3_S01 & R4_M15_ADX_ONLY in all stages; blocked in R1_M14 & R2_M14_NO_DBPS strictly by M30_ADXSlope5=NaN."
        else:
            s1_r1 = "REJECT_FILTER (M15_ADX_Ag=40.24 > 30.0 even with fillna(0))"
            s2_r1 = "REJECT_INVALID_AND_FILTER (M30_ADXSlope5=NaN & M15_ADX_Ag=40.24 > 30)"
            s4_r1 = "REJECT_INVALID (M30_ADXSlope5=NaN; Fail-Closed)"
            impact_r1 = "REJECTED_IN_ALL_STAGES (Zero diff on R1_M14; accounted for 3rd NaN on U01_50)"
            note_r34 = "Rejected by M15_ADX_AgainstOnly=40.24 > 30 across R1..R4."

        s1_s2_rows.append({
            "Batch_SetupID": f"B1_S{sid_val:04d}",
            "SetupID": sid_val,
            "SignalID": int(r["SignalID_int"]),
            "Step1FillTime": str(r["Step1FillTime"]),
            "CloseTime": str(r["CloseTime"]),
            "Direction": str(r["Direction"]),
            "FinalEvent": str(r["FinalEvent"]),
            "FinalProfit_USD": round(float(r["FinalProfit"]), 2),
            "RX_M15_ADX": m15_adx_v,
            "RX_M15_DIPlus": m15_pdi_v,
            "RX_M15_DIMinus": m15_mdi_v,
            "RX_M30_ADXSlope5": m30_slp_v,
            "PreEntry_D_bps": dbps_val,
            "Stage1_f0ec3c83_R1_Decision": s1_r1,
            "Stage2_66d1c491_R1_Decision": s2_r1,
            "Stage4_FailClosed_R1_Decision": s4_r1,
            "R1_Discrepancy_Contribution": impact_r1,
            "R3_R4_Warmup_Note": note_r34,
        })

    # Verify exact arithmetic reconciliation for R1_M14
    r1_ref = [x for x in hist_rows if x["Build"] == "R1_M14"][0]
    r0_ref = [x for x in hist_rows if x["Build"] == "R0_CONTROL"][0]
    reconcil_diff_usd = round(float(s1_s2_rows[0]["FinalProfit_USD"] + s1_s2_rows[1]["FinalProfit_USD"]), 2)
    assert r0_ref["Realized_CloseDT_BalanceMaxDD_USD"] == 1080.89, f"Expected R0 CloseDT MaxDD=1080.89, got {r0_ref['Realized_CloseDT_BalanceMaxDD_USD']}"
    assert r1_ref["Realized_Setups"] == 1069, f"Expected R1 realized=1069, got {r1_ref['Realized_Setups']}"
    assert r1_ref["NetProfit_USD"] == 2907.44, f"Expected R1 net=2907.44, got {r1_ref['NetProfit_USD']}"
    assert reconcil_diff_usd == 4.08, f"Expected B1_S0001+B1_S0002=4.08, got {reconcil_diff_usd}"
    assert round(r1_ref["NetProfit_USD"] + reconcil_diff_usd, 2) == 2911.52

    # Atomic CSV publication
    out_results_dir.mkdir(parents=True, exist_ok=True)
    atomic_write_text(out_results_dir / "01_historical_reference_closedt_metrics.csv", pd.DataFrame(hist_rows).to_csv(index=False))
    atomic_write_text(out_results_dir / "02_r1_m14_stage1_stage2_setupid_reconciliation.csv", pd.DataFrame(s1_s2_rows).to_csv(index=False))
    atomic_write_text(out_results_dir / "03_python_emulation_parity_summary.csv", pd.DataFrame(emul_parity_rows).to_csv(index=False))
    atomic_write_text(out_results_dir / "04_historical_yearly_closedt_breakdown.csv", pd.concat(yearly_frames, ignore_index=True).to_csv(index=False))

    return {
        "repo_dataset_bijection": bij_counts,
        "inferred_symbol_digits": inferred_digits,
        "r0_closedt_maxdd_usd": r0_ref["Realized_CloseDT_BalanceMaxDD_USD"],
        "r0_reproduces_1080_89_exact": (r0_ref["Realized_CloseDT_BalanceMaxDD_USD"] == 1080.89),
        "r1_reconciliation": {
            "stage1_fillna0_setups": 1071,
            "stage1_fillna0_net_usd": 2911.52,
            "stage2_and_stage4_fail_closed_setups": r1_ref["Realized_Setups"],
            "stage2_and_stage4_fail_closed_net_usd": r1_ref["NetProfit_USD"],
            "exact_delta_setups": -2,
            "exact_delta_net_usd": -reconcil_diff_usd,
            "setup_ids": ["B1_S0001 (+$1.55)", "B1_S0002 (+$2.53)"],
            "reconciled_to_exact_cent": True,
        },
        "python_emulation_parity": {
            "parity_type": "PYTHON_EMULATION_PARITY_ONLY",
            "real_mql5_mt5_parity_status": "PENDING_REAL_MT5_COMPILATION_AND_BACKTEST",
            "total_evaluations": int(sum(r["Rows"] for r in emul_parity_rows)),
            "total_mismatches": int(sum(r["Mismatch_Emul_vs_VecPython"] + r["Mismatch_Active_vs_Counterfactual"] for r in emul_parity_rows)),
            "passed": all(r["Mismatch_Emul_vs_VecPython"] == 0 and r["Mismatch_Active_vs_Counterfactual"] == 0 for r in emul_parity_rows),
        },
        "historical_reference_rows": hist_rows,
    }


# =============================================================================
# 10. 52 UNIT & ADVERSARIAL REGRESSION TESTS (COVERING ALL 12 AUDIT ITEMS!)
# =============================================================================
def run_unit_and_adversarial_tests(repo_root: pathlib.Path, out_results_dir: pathlib.Path) -> Dict[str, Any]:
    results: List[Dict[str, Any]] = []

    def record(test_id: str, audit_item: str, desc: str, passed: bool, detail: str = "") -> None:
        results.append({
            "TestID": test_id,
            "AuditItem": audit_item,
            "Description": desc,
            "Passed": bool(passed),
            "Detail": detail,
        })

    base_emul = dict(
        bullish=True, rsi_slope=-1.50, m15_adx=25.0, m15_pdi=10.0, m15_mdi=20.0,
        m30_adx_s1=22.5, m30_adx_s6=20.0, raw_d=4.40, valid_d=True, ref_price=2000.0, symbol_digits=2,
    )

    with tempfile.TemporaryDirectory(prefix="fam_s4_1_tests_") as tmp_s:
        tmp = pathlib.Path(tmp_s)

        # --- ITEM #1: Date window 2014.01.01 .. 2026.08.21 & Forward=No ---
        good_log = tmp / "good.log"
        good_log.write_text(
            "XAUUSD,M1 (Broker): every tick based on real ticks\n"
            "FromDate=2014.01.01\nToDate=2026.08.21\nForwardMode=0\n"
            "Deposit=100000\nCurrency=USD\nLeverage=1:100\n"
            "inp_p5_run_tag=R1_M14\ninp_p5_invalid_policy=0\n",
            encoding="utf-8",
        )
        r_good = parse_mt5_tester_log_file(good_log, expected_build="R1_M14")
        record("T01", "Item_01", "MT5 log accepts pinned 2014.01.01..2026.08.21 & ForwardMode=0", r_good["passed"], str(r_good["failures"]))

        bad_date_log = tmp / "bad_date.log"
        bad_date_log.write_text(
            "XAUUSD,M1: every tick based on real ticks\nFromDate=2014.01.03\nToDate=2026.07.31\n"
            "ForwardMode=0\nDeposit=100000\nCurrency=USD\nLeverage=100\n",
            encoding="utf-8",
        )
        r_bd = parse_mt5_tester_log_file(bad_date_log)
        record("T02", "Item_01", "MT5 log REJECTS old Stage 4 window 2014.01.03..2026.07.31", (not r_bd["passed"]) and any("FROM_DATE_MISMATCH" in x for x in r_bd["failures"]), str(r_bd["failures"]))

        fwd_log = tmp / "fwd.log"
        fwd_log.write_text(
            "XAUUSD,M1: every tick based on real ticks\nFromDate=2014.01.01\nToDate=2026.08.21\n"
            "ForwardMode=1\nDeposit=100000\nCurrency=USD\nLeverage=100\n",
            encoding="utf-8",
        )
        r_fwd = parse_mt5_tester_log_file(fwd_log)
        record("T03", "Item_01", "MT5 log REJECTS ForwardMode=1 (Forward!=No)", (not r_fwd["passed"]) and any("FORWARD_MODE_NOT_ZERO" in x for x in r_fwd["failures"]), str(r_fwd["failures"]))

        dbg_log = tmp / "dbg.log"
        dbg_log.write_text(
            "Expert FAM_Stage4_Research_Filters.ex5 is a debug version and is not optimized\n"
            "XAUUSD,M1: every tick based on real ticks\nFromDate=2014.01.01\nToDate=2026.08.21\n"
            "ForwardMode=0\nDeposit=100000\nCurrency=USD\nLeverage=100\n",
            encoding="utf-8",
        )
        r_dbg = parse_mt5_tester_log_file(dbg_log)
        record("T04", "Item_01", "MT5 log REJECTS Debug EX5 build (Validator v4 Gate 1)", (not r_dbg["passed"]) and "DEBUG_BUILD_DETECTED_IN_MT5_LOG" in r_dbg["failures"], str(r_dbg["failures"]))

        # --- ITEM #2: CloseDT + SetupID MaxDD ordering (synthetic + real R0=$1,080.89) ---
        df_dd = pd.DataFrame({
            "SetupID_int": [1, 2, 3],
            # Open order [-100, +100, -100] gives MaxDD=$100; CloseDT order [+100, -100, -100] gives peak=$100 -> trough=-$100 => MaxDD=$200!
            "CloseDT": pd.to_datetime(["2020-01-03 10:00:00", "2020-01-01 10:00:00", "2020-01-02 10:00:00"]),
            "FinalProfit_num": [-100.0, 100.0, -100.0],
        })
        dd_res = compute_realized_maxdd(df_dd)
        record("T05", "Item_02", "compute_realized_maxdd orders by CloseDT+SetupID ($200 vs open-order $100)", dd_res["realized_maxdd_usd"] == 200.0 and dd_res["peak_usd"] == 100.0 and dd_res["trough_usd"] == -100.0, str(dd_res))

        df_dd_tie = pd.DataFrame({
            "SetupID_int": [20, 10],
            "CloseDT": pd.to_datetime(["2020-01-01 10:00:00", "2020-01-01 10:00:00"]),
            "FinalProfit_num": [50.0, -80.0],
        })
        # Tie on CloseDT -> SetupID 10 (-80) precedes SetupID 20 (+50) -> MaxDD = $80 (not $30)
        dd_tie = compute_realized_maxdd(df_dd_tie)
        record("T06", "Item_02", "compute_realized_maxdd breaks CloseDT ties deterministically by SetupID", dd_tie["realized_maxdd_usd"] == 80.0, str(dd_tie))

        # --- ITEM #3: Validator v4 strict EOT_OPEN & censored separation ---
        lbl_eot = pd.DataFrame({
            "SetupID": [1, 2, 3],
            "FinalEvent": ["TP", "STOP", "EOT_OPEN"],
            "CloseTime": ["2020.01.01 10:00:00", "2020.01.02 10:00:00", "2026.08.20 23:59:57"],
            "FinalProfit": [10.0, -300.0, 0.0],
            "IsCensored": [0, 0, 1],
            "IsFinalized": [1, 1, 1],  # Crucial: MT5 sets IsFinalized=1 on EOT_OPEN!
            "CensorReason": ["", "", "EOT_OPEN"],
        })
        ok_p, errs_p, r_df, c_df = partition_realized_vs_censored(lbl_eot)
        record("T07", "Item_03", "EOT_OPEN with IsFinalized=1 & IsCensored=1 strictly excluded from realized", ok_p and len(r_df) == 2 and len(c_df) == 1 and int(c_df["SetupID_int"].iloc[0]) == 3, str(errs_p))

        lbl_missing_col = lbl_eot.drop(columns=["CensorReason"])
        ok_mc, errs_mc, _, _ = partition_realized_vs_censored(lbl_missing_col)
        record("T08", "Item_03", "Missing mandatory label column (CensorReason) fails closed", (not ok_mc) and any("LABELS_MISSING_MANDATORY_COLUMNS" in e for e in errs_mc), str(errs_mc))

        lbl_eot_badflag = lbl_eot.copy()
        lbl_eot_badflag.loc[2, "IsCensored"] = 0
        ok_eb, errs_eb, _, _ = partition_realized_vs_censored(lbl_eot_badflag)
        record("T09", "Item_03", "EOT_OPEN with IsCensored=0 fails closed (cross-consistency guard)", (not ok_eb) and any("EOT_OPEN_WITH_IS_CENSORED_0" in e for e in errs_eb), str(errs_eb))

        # --- ITEM #4 & #5: SignalID identity, Freed Slot, Outcome separation & TRUE Matched PreservedWins ---
        ctrl_g = pd.DataFrame({
            "SignalID": [1, 2, 3, 4],
            "SignalTime": ["2020.01.01 01:00:00", "2020.01.01 02:00:00", "2020.01.01 03:00:00", "2020.01.01 04:00:00"],
            "Direction": ["BUY", "BUY", "SELL", "SELL"],
            "PivotKeys": ["P1", "P2", "P3", "P4"],
            "GateDecision": ["ALLOW", "BYPASSED", "ALLOW", "ALLOW"],
            "ExecutionStatus": ["OPENED", "NOT_ATTEMPTED", "OPENED", "OPENED"],
            "SetupID": [1, 0, 2, 3],
        })
        cand_g = pd.DataFrame({
            "SignalID": [1, 2, 3, 4],
            "SignalTime": ["2020.01.01 01:00:00", "2020.01.01 02:00:00", "2020.01.01 03:00:00", "2020.01.01 04:00:00"],
            "Direction": ["BUY", "BUY", "SELL", "SELL"],
            "PivotKeys": ["P1", "P2", "P3", "P4"],
            "GateDecision": ["ALLOW", "ALLOW", "REJECT_FILTER", "ALLOW"],
            "ExecutionStatus": ["OPENED", "OPENED", "SKIPPED_BY_FILTER", "OPENED"],
            "SetupID": [1, 2, 0, 3],
        })
        # Control: Setup1(Sig1)=TP +10, Setup2(Sig3)=TP -2 (neg-net TP!), Setup3(Sig4)=STOP -300
        ctrl_l = pd.DataFrame({
            "SetupID": [1, 2, 3], "FinalEvent": ["TP", "TP", "STOP"],
            "CloseTime": ["2020.01.01 01:30:00", "2020.01.01 03:30:00", "2020.01.01 04:30:00"],
            "FinalProfit": [10.0, -2.0, -300.0], "IsCensored": [0, 0, 0], "IsFinalized": [1, 1, 1], "CensorReason": ["", "", ""],
        })
        # Candidate: Setup1(Sig1)=TP +10 (preserved!), Setup2(Sig2)=TP +15 (FREED SLOT NEW WIN!), Setup3(Sig4)=EOT_OPEN (CENSORED!)
        cand_l = pd.DataFrame({
            "SetupID": [1, 2, 3], "FinalEvent": ["TP", "TP", "EOT_OPEN"],
            "CloseTime": ["2020.01.01 01:30:00", "2020.01.01 02:30:00", "2026.08.20 23:59:57"],
            "FinalProfit": [10.0, 15.0, 0.0], "IsCensored": [0, 0, 1], "IsFinalized": [1, 1, 1], "CensorReason": ["", "", "EOT_OPEN"],
        })
        _, _, c_r, c_c = partition_realized_vs_censored(ctrl_l)
        _, _, k_r, k_c = partition_realized_vs_censored(cand_l)
        ok_t, errs_t, tel = compute_freed_slot_and_preserved_wins(ctrl_g, c_r, c_c, cand_g, k_r, k_c)
        # Candidate has 2 own wins (Sig1 & Sig2), BUT ONLY 1 PreservedWin matched to Control (Sig1) + 1 FreedSlot win (Sig2)!
        record(
            "T10", "Item_04_05",
            "TRUE PreservedWins=1 (matched Sig1), CandidateOwnWins=2, FreedSlotWin=1 (Sig2), EOT_OPEN excluded",
            ok_t
            and tel["preserved_profit_wins_matched_to_control"] == 1
            and tel["candidate_own_realized_profit_wins_total"] == 2
            and tel["freed_slot_opened_total"] == 1
            and tel["freed_slot_profit_wins_gt0"] == 1
            and tel["control_realized_tp_total"] == 2
            and tel["control_realized_profit_wins_total"] == 1,  # Sig3 was TP with -2.0 -> NOT ProfitWin!
            str(tel),
        )

        # PivotKeys mismatch on same SignalID must FAIL CLOSED (Item #4)
        cand_g_badpiv = cand_g.copy()
        cand_g_badpiv.loc[1, "PivotKeys"] = "P2_TAMPERED"
        ok_bp, errs_bp, _ = compute_freed_slot_and_preserved_wins(ctrl_g, c_r, c_c, cand_g_badpiv, k_r, k_c)
        record("T11", "Item_04", "PivotKeys mismatch on matched SignalID fails closed", (not ok_bp) and any("PIVOT_KEYS" in e for e in errs_bp), str(errs_bp))

        # Duplicate SignalID must FAIL CLOSED (Item #4)
        cand_g_dup = cand_g.copy()
        cand_g_dup.loc[3, "SignalID"] = 3
        ok_ds, errs_ds, _ = validate_signal_id_integrity(cand_g_dup, "DupTest")
        record("T12", "Item_04", "Duplicate SignalID fails closed", (not ok_ds) and any("DUPLICATE_SIGNAL_ID" in e for e in errs_ds), str(errs_ds))

        # Negative-net TP outcome separation (Item #5)
        ctrl_f = pd.DataFrame({"SetupID": [1, 2, 3], "MaxStep": [1, 2, 5], "Direction": ["BUY", "SELL", "SELL"], "Step1FillTime": ["2020.01.01 01:00:00", "2020.01.01 03:00:00", "2020.01.01 04:00:00"]})
        m_ctrl, _ = compute_build_metrics("R0_CONTROL", c_r, c_c, ctrl_f)
        record(
            "T13", "Item_05",
            "Negative-net TP separated: TP=2, ProfitWins=1, ProfitLosses=2 (1 STOP + 1 neg-net TP)",
            m_ctrl["TP_Count"] == 2 and m_ctrl["STOP_Count"] == 1 and m_ctrl["ProfitWins_GT0"] == 1 and m_ctrl["ProfitLosses_LT0"] == 2 and m_ctrl["TP_WithNegativeNetProfit_Count"] == 1,
            str({k: m_ctrl[k] for k in ["TP_Count", "STOP_Count", "ProfitWins_GT0", "ProfitLosses_LT0", "TP_WithNegativeNetProfit_Count"]}),
        )

        # --- ITEM #6: Strict 1-to-1 zero-orphan SetupID bijection & ZERO fillna(0) on FinalProfit ---
        feat_orphan = ctrl_f.iloc[:2].copy()  # Missing SetupID=3!
        ok_orp, errs_orp, _ = validate_setup_id_bijection(ctrl_g, feat_orphan, ctrl_l)
        record("T14", "Item_06", "Orphan SetupID between SignalGate/Labels and Features fails closed", (not ok_orp) and any("ORPHAN_MISMATCH" in e for e in errs_orp), str(errs_orp))

        lbl_nan_fp = ctrl_l.copy()
        lbl_nan_fp.loc[1, "FinalProfit"] = np.nan
        ok_nfp, errs_nfp, _, _ = partition_realized_vs_censored(lbl_nan_fp)
        record("T15", "Item_06", "Missing/NaN FinalProfit fails closed (NEVER fillna(0.0)!)", (not ok_nfp) and any("NONFINITE_FINAL_PROFIT" in e for e in errs_nfp), str(errs_nfp))

        # --- ITEM #7: ZERO hardcoded digits=2 & Fail-Closed WouldPass blank/garbage check ---
        try:
            python_emulate_stage4_signal(6, **{**base_emul, "symbol_digits": None, "exported_rounded_d": None})
            raised_no_digits = False
        except ValueError:
            raised_no_digits = True
        record("T16", "Item_07", "Missing both symbol_digits & exported_rounded_d raises ValueError (no hardcoded digits=2)", raised_no_digits)

        # JPY-like 3-digit instrument: raw_d=0.3304, ref=150.0 -> digits=3 => rounded_d=0.330 => dbps=22.000 (PASS);
        # whereas digits=2 would wrongly round to 0.33 -> 22.0, test 0.334 -> digits=3 gives 0.334 (22.27 FAIL), digits=2 gives 0.33 (22.0 PASS)!
        res_jpy3 = python_emulate_stage4_signal(6, **{**base_emul, "raw_d": 0.334, "ref_price": 150.0, "symbol_digits": 3})
        res_jpy2 = python_emulate_stage4_signal(6, **{**base_emul, "raw_d": 0.334, "ref_price": 150.0, "symbol_digits": 2})
        record("T17", "Item_07", "Dynamic symbol_digits=3 (JPY) differs cleanly from digits=2 (0.334 -> 22.267bps REJECT vs 22.0bps)", (not res_jpy3.allow) and res_jpy2.allow and abs(res_jpy3.rounded_d - 0.334) < 1e-9, f"d3={res_jpy3.d_bps:.3f}, d2={res_jpy2.d_bps:.3f}")

        # Exported MQL5 S4_PreEntry_RoundedD respected directly (5-digit FX: rounded_d=0.00221, ref=1.00000 -> 22.1 bps REJECT)
        res_fx5 = python_emulate_stage4_signal(6, **{**base_emul, "raw_d": 0.002214, "exported_rounded_d": 0.00221, "ref_price": 1.00000, "symbol_digits": None})
        record("T18", "Item_07", "MQL5-exported S4_PreEntry_RoundedD (5-digit FX) used directly without rounding to 2 decimals", (not res_fx5.allow) and abs(res_fx5.d_bps - 22.1) < 1e-6, f"dbps={res_fx5.d_bps:.4f}")

        # Blank / invalid WouldPass flags fail closed
        bad_flags = ["", " ", None, np.nan, "PASS", "true", "2", "-1", "0.5"]
        all_bad_rejected = all(not parse_binary_flag_fail_closed(x)[0] for x in bad_flags)
        all_good_ok = parse_binary_flag_fail_closed("0") == (True, False) and parse_binary_flag_fail_closed("1") == (True, True)
        record("T19", "Item_07", "parse_binary_flag_fail_closed rejects ALL blank/NaN/garbage tokens (never false PASS)", all_bad_rejected and all_good_ok)

        # End-to-end CSV test with blank S4_WouldPass_R1 -> evaluate_real_mt5_run MUST fail closed!
        syn_dir = tmp / "syn_blank_flag"
        syn_dir.mkdir()
        row_dict = {c: "" for c in EXPECTED_71_GATE_COLS}
        row_dict.update({
            "SignalID": "1", "SignalTime": "2020.01.02 10:00:00", "Direction": "BUY", "PivotKeys": "P1",
            "RSI_M5_Slope5": "-1.500000", "GateDecision": "ALLOW", "ExecutionStatus": "OPENED", "SetupID": "1",
            "RunID": "R1_M14_1", "WouldAllowIfSlotFree": "1",
            "S4_M15_Valid": "1", "S4_M15_ADX": "25.0", "S4_M15_DIPlus": "10.0", "S4_M15_DIMinus": "20.0",
            "S4_M30_Valid": "1", "S4_M30_ADX_S1": "22.5", "S4_M30_ADX_S6": "20.0",
            "S4_DBps_Valid": "1", "S4_PreEntry_RawD": "4.400000", "S4_PreEntry_RoundedD": "4.40",
            "S4_PreEntry_RefPrice": "2000.00", "S4_PreEntry_D_bps": "22.000000",
            "S4_WouldPass_R0": "1", "S4_WouldPass_R1": "", "S4_WouldPass_R2": "1", "S4_WouldPass_R3": "1", "S4_WouldPass_R4": "1",
        })
        pd.DataFrame([row_dict]).to_csv(syn_dir / "gate.csv", index=False)
        pd.DataFrame([{"SetupID": 1, "MaxStep": 1, "Direction": "BUY", "Step1FillTime": "2020.01.02 10:01:00"}]).to_csv(syn_dir / "feats.csv", index=False)
        pd.DataFrame([{
            "SetupID": 1, "FinalEvent": "TP", "CloseTime": "2020.01.02 10:30:00",
            "FinalProfit": 5.0, "IsCensored": 0, "IsFinalized": 1, "CensorReason": "", "MaxDDMoney": 1.0,
        }]).to_csv(syn_dir / "lbls.csv", index=False)
        ev_blank = evaluate_real_mt5_run("R1_M14", syn_dir / "gate.csv", syn_dir / "feats.csv", syn_dir / "lbls.csv")
        record("T20", "Item_07", "evaluate_real_mt5_run FAILS CLOSED on blank S4_WouldPass_R1", (not ev_blank["overall_passed"]) and (not ev_blank["parity_ok"]) and ev_blank["parity_diagnostics"]["invalid_cf_flags"]["R1"] == 1, str(ev_blank["gate_failures"]))

        # --- ITEM #8: Official MT5 HTML & XML Report Equity DD separated from Est EqDD ---
        html_rep = tmp / "R1_M14.htm"
        html_rep.write_text(
            "<table><tr><td>Total Net Profit:</td><td><b>2 907.44</b></td></tr>"
            "<tr><td>Profit Factor:</td><td><b>3.77</b></td></tr>"
            "<tr><td>Balance Drawdown Maximal:</td><td><b>345.26 (0.34%)</b></td></tr>"
            "<tr><td>Equity Drawdown Maximal:</td><td><b>512.88 (0.51%)</b></td></tr>"
            "<tr><td>Total Trades:</td><td><b>1 069</b></td></tr></table>",
            encoding="utf-8",
        )
        pr_html = parse_mt5_official_report(html_rep)
        record(
            "T21", "Item_08",
            "Official MT5 HTML Report parses EquityDD=$512.88 & BalanceDD=$345.26 cleanly",
            pr_html["parse_ok"] and pr_html["official_mt5_equity_dd_maximal_usd"] == 512.88 and pr_html["official_mt5_balance_dd_maximal_usd"] == 345.26,
            f"eq_dd={pr_html['official_mt5_equity_dd_maximal_usd']}, bal_dd={pr_html['official_mt5_balance_dd_maximal_usd']}, net={pr_html['official_mt5_total_net_profit_usd']}",
        )

        pr_none = parse_mt5_official_report(None)
        record(
            "T22", "Item_08",
            "Missing Official MT5 report returns None & NOT_PROVIDED_PENDING_REAL_MT5 (never conflated with Est EqDD)",
            (not pr_none["official_mt5_report_provided"]) and pr_none["official_mt5_equity_dd_maximal_usd"] is None,
        )

        # --- ITEM #11: Cross-Run Archive Isolation & Contamination Detector ---
        arch = tmp / "arch_test"
        for b in ["R0_CONTROL", "R1_M14"]:
            (arch / b / "common_files").mkdir(parents=True)
            (arch / b / "common_files" / f"Phase5_SignalGate_{b}_123.csv").write_text(f"SignalID,RunID\n1,{b}_123\n", encoding="utf-8")
            (arch / b / "common_files" / "RX_XAUUSD_Features.csv").write_text(f"SetupID,Tag\n1,{b}\n", encoding="utf-8")
            # Intentionally write IDENTICAL RX_XAUUSD_Labels.csv (simulating forgotten FILE_COMMON archival!)
            (arch / b / "common_files" / "RX_XAUUSD_Labels.csv").write_text("SetupID,FinalProfit\n1,10.0\n", encoding="utf-8")
        ok_iso_bad, iso_errs_bad, _ = validate_run_archive_isolation({"R0_CONTROL": arch / "R0_CONTROL", "R1_M14": arch / "R1_M14"})
        record("T23", "Item_11", "Archive contamination detector CATCHES identical overwritten RX_XAUUSD_Labels.csv across runs", (not ok_iso_bad) and any("CROSS_RUN_OVERWRITE_LABELS_SHA256" in e for e in iso_errs_bad), str(iso_errs_bad))

        # Fix R1_M14 Labels to be distinct -> passes isolation check!
        (arch / "R1_M14" / "common_files" / "RX_XAUUSD_Labels.csv").write_text("SetupID,FinalProfit\n1,12.5\n", encoding="utf-8")
        ok_iso_good, iso_errs_good, _ = validate_run_archive_isolation({"R0_CONTROL": arch / "R0_CONTROL", "R1_M14": arch / "R1_M14"})
        record("T24", "Item_11", "Archive contamination detector PASSES properly isolated distinct build archives", ok_iso_good, str(iso_errs_good))

        # --- EXTRA END-TO-END POSITIVE & XML/BIJECTION TESTS (T53..T55) ---
        xml_rep = tmp / "R1_M14.xml"
        xml_rep.write_text(
            '<?xml version="1.0"?>'
            '<Workbook xmlns="urn:schemas-microsoft-com:office:spreadsheet">'
            '<Worksheet><Table>'
            '<Row><Cell><Data>Balance Drawdown Maximal:</Data></Cell><Cell><Data>345.26 (0.34%)</Data></Cell></Row>'
            '<Row><Cell><Data>Equity Drawdown Maximal:</Data></Cell><Cell><Data>498.75 (0.49%)</Data></Cell></Row>'
            '</Table></Worksheet></Workbook>',
            encoding="utf-8",
        )
        pr_xml = parse_mt5_official_report(xml_rep)
        record(
            "T53", "Item_08",
            "Official MT5 XML SpreadsheetML Report parses EquityDD=$498.75 & BalanceDD=$345.26",
            pr_xml["parse_ok"] and pr_xml["official_mt5_equity_dd_maximal_usd"] == 498.75 and pr_xml["official_mt5_balance_dd_maximal_usd"] == 345.26,
            f"eq_dd={pr_xml['official_mt5_equity_dd_maximal_usd']}, bal_dd={pr_xml['official_mt5_balance_dd_maximal_usd']}",
        )

        bad_open_g = ctrl_g.copy()
        bad_open_g.loc[0, "SetupID"] = 0  # OPENED row with SetupID=0 must fail closed!
        ok_bo, errs_bo, _ = validate_setup_id_bijection(bad_open_g, ctrl_f, ctrl_l)
        record("T54", "Item_06", "SignalGate OPENED row with SetupID=0 fails closed", (not ok_bo) and any("OPENED_WITH_NONPOSITIVE_SETUP_ID" in e for e in errs_bo), str(errs_bo))

        # End-to-end GREEN pass of evaluate_real_mt5_run (valid 71-col CSV + valid HTML report + valid pinned log!)
        row_ok = dict(row_dict)
        row_ok["S4_WouldPass_R1"] = "1"
        pd.DataFrame([row_ok]).to_csv(syn_dir / "gate_ok.csv", index=False)
        ev_ok = evaluate_real_mt5_run(
            "R1_M14",
            syn_dir / "gate_ok.csv",
            syn_dir / "feats.csv",
            syn_dir / "lbls.csv",
            mt5_report_path=html_rep,
            tester_log_path=good_log,
            control_artifacts=(syn_dir / "gate_ok.csv", syn_dir / "feats.csv", syn_dir / "lbls.csv"),
        )
        record(
            "T55", "Item_01_11",
            "End-to-end GREEN evaluate_real_mt5_run passes with pinned log, HTML EqDD ($512.88), zero-orphan join & matched PreservedWins=1",
            ev_ok["overall_passed"]
            and ev_ok["parity_ok"]
            and ev_ok["metrics"]["Official_MT5_EquityDD_Maximal_USD"] == 512.88
            and ev_ok["metrics"]["Estimated_SingleSeq_EqDD_Approx_USD"] == 1.0
            and ev_ok["metrics"]["Preserved_ProfitWins_MatchedToControl"] == 1,
            str(ev_ok["gate_failures"]),
        )

    # --- ITEM #12 + ALL 28 FILTER BOUNDARY / WARMUP / LOOKAHEAD / ISOLATION REGRESSION CASES ---
    t_1130 = 1700000400
    filter_cases = [
        ("T25", "Item_12", "R1 exact boundaries PASS", python_emulate_stage4_signal(6, **{**base_emul, "rsi_slope": -1.318500, "m15_adx": 30.0, "m30_adx_s1": 22.5, "m30_adx_s6": 20.0, "raw_d": 4.40, "ref_price": 2000.0}), True, "ALLOW", ""),
        ("T26", "Item_12", "R1 T01 > -1.318500 REJECT", python_emulate_stage4_signal(6, **{**base_emul, "rsi_slope": -1.318499}), False, "REJECT_FILTER", "T01_RSI_M5_GT_THR"),
        ("T27", "Item_12", "R1 M15_ADX_Ag > 30 REJECT", python_emulate_stage4_signal(6, **{**base_emul, "m15_adx": 30.000001}), False, "REJECT_FILTER", "M15_ADX_AG_GT_MAX"),
        ("T28", "Item_12", "R1 M30_Slope5 > 0.50 REJECT", python_emulate_stage4_signal(6, **{**base_emul, "m30_adx_s1": 22.5001, "m30_adx_s6": 20.0}), False, "REJECT_FILTER", "M30_ADX_SLOPE5_GT_MAX"),
        ("T29", "Item_12", "R1 D_bps > 22 REJECT", python_emulate_stage4_signal(6, **{**base_emul, "raw_d": 4.41, "ref_price": 2000.0}), False, "REJECT_FILTER", "DBPS_GT_MAX"),
        ("T30", "Item_12", "BUY high ADX WITH trend PASS", python_emulate_stage4_signal(6, **{**base_emul, "bullish": True, "m15_adx": 75.0, "m15_pdi": 40.0, "m15_mdi": 10.0}), True, "ALLOW", ""),
        ("T31", "Item_12", "SELL high ADX WITH trend PASS", python_emulate_stage4_signal(6, **{**base_emul, "bullish": False, "m15_adx": 75.0, "m15_pdi": 10.0, "m15_mdi": 40.0}), True, "ALLOW", ""),
        ("T32", "Item_12", "SELL high ADX AGAINST trend REJECT", python_emulate_stage4_signal(6, **{**base_emul, "bullish": False, "m15_adx": 35.0, "m15_pdi": 35.0, "m15_mdi": 12.0}), False, "REJECT_FILTER", "M15_ADX_AG_GT_MAX"),
        ("T33", "Item_12", "BUY DI tie gives 0 PASS", python_emulate_stage4_signal(6, **{**base_emul, "bullish": True, "m15_adx": 60.0, "m15_pdi": 20.0, "m15_mdi": 20.0}), True, "ALLOW", ""),
        ("T34", "Item_12", "SELL DI tie gives 0 PASS", python_emulate_stage4_signal(6, **{**base_emul, "bullish": False, "m15_adx": 60.0, "m15_pdi": 20.0, "m15_mdi": 20.0}), True, "ALLOW", ""),
        ("T35", "Item_12", "Negative M30 slope PASS", python_emulate_stage4_signal(6, **{**base_emul, "m30_adx_s1": 15.0, "m30_adx_s6": 30.0}), True, "ALLOW", ""),
        ("T36", "Item_12", "All 4 clauses fail -> logs all 4 reasons", python_emulate_stage4_signal(6, **{**base_emul, "rsi_slope": 0.5, "m15_adx": 45.0, "m30_adx_s1": 30.0, "m30_adx_s6": 20.0, "raw_d": 6.0}), False, "REJECT_FILTER", "T01_RSI_M5_GT_THR|M15_ADX_AG_GT_MAX|M30_ADX_SLOPE5_GT_MAX|DBPS_GT_MAX"),
        ("T37", "Item_12", "R0_CONTROL ignores high Stage 4 features", python_emulate_stage4_signal(1, **{**base_emul, "m15_adx": 80.0, "m30_adx_s1": 50.0, "m30_adx_s6": 10.0, "raw_d": 15.0}), True, "ALLOW", ""),
        ("T38", "Item_12", "R0_CONTROL ignores invalid Stage 4 features", python_emulate_stage4_signal(1, **{**base_emul, "m15_adx": None, "m30_adx_s1": None, "raw_d": None, "valid_d": False}), True, "ALLOW", ""),
        ("T39", "Item_12", "R2_M14_NO_DBPS ignores invalid D_bps", python_emulate_stage4_signal(7, **{**base_emul, "raw_d": None, "valid_d": False}), True, "ALLOW", ""),
        ("T40", "Item_12", "R3_S01 ignores invalid M30 slope", python_emulate_stage4_signal(8, **{**base_emul, "m30_adx_s1": None, "m30_adx_s6": None}), True, "ALLOW", ""),
        ("T41", "Item_12", "R4_M15_ADX_ONLY ignores invalid M30 & D_bps", python_emulate_stage4_signal(9, **{**base_emul, "m30_adx_s1": None, "m30_adx_s6": None, "raw_d": None, "valid_d": False}), True, "ALLOW", ""),
        ("T42", "Item_12", "M15 warmup history fail-closed", python_emulate_stage4_signal(6, **{**base_emul, "m15_bars": 15}), False, "REJECT_INVALID", "INVALID_M15_ADX_WARMUP_HISTORY"),
        ("T43", "Item_12", "M15 BarsCalculated fail-closed", python_emulate_stage4_signal(6, **{**base_emul, "m15_bars_calc": 15}), False, "REJECT_INVALID", "INVALID_M15_ADX_NOT_CALCULATED"),
        ("T44", "Item_12", "M30 warmup history fail-closed", python_emulate_stage4_signal(6, **{**base_emul, "m30_bars": 20}), False, "REJECT_INVALID", "INVALID_M30_ADX_WARMUP_HISTORY"),
        ("T45", "Item_12", "M30 BarsCalculated fail-closed", python_emulate_stage4_signal(6, **{**base_emul, "m30_bars_calc": 20}), False, "REJECT_INVALID", "INVALID_M30_ADX_NOT_CALCULATED"),
        ("T46", "Item_12", "M15 ADX > 100 fail-closed", python_emulate_stage4_signal(6, **{**base_emul, "m15_adx": 105.0}), False, "REJECT_INVALID", "INVALID_M15_ADX_OUT_OF_RANGE"),
        ("T47", "Item_12", "M30 ADX < 0 fail-closed", python_emulate_stage4_signal(6, **{**base_emul, "m30_adx_s6": -0.1}), False, "REJECT_INVALID", "INVALID_M30_ADX_OUT_OF_RANGE"),
        ("T48", "Item_12", "D_bps zero ref_price fail-closed", python_emulate_stage4_signal(6, **{**base_emul, "ref_price": 0.0}), False, "REJECT_INVALID", "INVALID_DBPS_REF_PRICE"),
        ("T49", "Item_12", "M15 exact closed-bar timestamp PASS", python_emulate_stage4_signal(6, **{**base_emul, "asof_time": t_1130 + 899, "m15_t0": t_1130 + 900, "m15_t1": t_1130}), True, "ALLOW", ""),
        ("T50", "Item_12", "M15 forming-bar lookahead BLOCKED", python_emulate_stage4_signal(6, **{**base_emul, "asof_time": t_1130 + 898, "m15_t0": t_1130 + 900, "m15_t1": t_1130}), False, "REJECT_INVALID", "INVALID_M15_LOOKAHEAD_GUARD"),
        ("T51", "Item_12", "M30 forming-bar lookahead BLOCKED", python_emulate_stage4_signal(6, **{**base_emul, "asof_time": t_1130 + 1798, "m30_t0": t_1130 + 1800, "m30_t1": t_1130, "m30_t6": t_1130 - 5 * 1800}), False, "REJECT_INVALID", "INVALID_M30_LOOKAHEAD_GUARD"),
        ("T52", "Item_12", "Fail-Open still rejects valid T01 violation", python_emulate_stage4_signal(6, **{**base_emul, "rsi_slope": 0.25, "m30_adx_s1": None, "invalid_policy": 1}), False, "REJECT_FILTER", "T01_RSI_M5_GT_THR"),
    ]
    for tid, aitem, desc, res, exp_a, exp_d, exp_r in filter_cases:
        ok = (res.allow == exp_a) and (res.gate_decision == exp_d) and (exp_r == "" or exp_r in res.reject_reason)
        record(tid, aitem, desc, ok, f"got=({res.allow},{res.gate_decision},{res.reject_reason})")

    out_results_dir.mkdir(parents=True, exist_ok=True)
    atomic_write_text(out_results_dir / "05_unit_and_adversarial_test_results.csv", pd.DataFrame(results).to_csv(index=False))

    n_pass = sum(1 for r in results if r["Passed"])
    return {
        "total_tests": len(results),
        "passed_tests": n_pass,
        "failed_tests": len(results) - n_pass,
        "passed": (n_pass == len(results)),
    }


# =============================================================================
# 11. MAIN CLI
# =============================================================================
def main() -> int:
    ap = argparse.ArgumentParser(description="FAM Stage 4.1 Fail-Closed Pre-Backtest & Post-MT5 Validator (v4.1)")
    ap.add_argument("--verify-prebacktest", action="store_true", help="Run full pre-backtest certification, repo historical CloseDT reference, SetupID reconciliation & 52 unit/adversarial tests")
    ap.add_argument("--repo-root", default=".", help="Git repository root")
    ap.add_argument("--evaluate-mt5-run", action="store_true", help="Audit a single archived real MT5 build folder")
    ap.add_argument("--build", choices=list(BUILDS.keys()))
    ap.add_argument("--run-dir", type=pathlib.Path)
    ap.add_argument("--control-run-dir", type=pathlib.Path, default=None)
    ap.add_argument("--symbol-digits", type=int, default=None)
    ap.add_argument("--out-json", type=pathlib.Path, default=None)
    ap.add_argument("--evaluate-mt5-suite", action="store_true", help="Audit all 5 archived real MT5 build folders with cross-run contamination guard")
    ap.add_argument("--archive-root", type=pathlib.Path)
    args = ap.parse_args()

    if args.evaluate_mt5_run:
        if not (args.build and args.run_dir):
            ap.error("--evaluate-mt5-run requires --build and --run-dir")
        art = locate_run_artifacts(args.run_dir, args.build)
        if not (art["gate_csv"] and art["features_csv"] and art["labels_csv"]):
            raise SystemExit(f"FAIL-CLOSED: Missing mandatory archived CSVs in {args.run_dir}: {art}")
        ctrl_art = None
        if args.control_run_dir is not None:
            ca = locate_run_artifacts(args.control_run_dir, "R0_CONTROL")
            if not (ca["gate_csv"] and ca["features_csv"] and ca["labels_csv"]):
                raise SystemExit(f"FAIL-CLOSED: Missing mandatory archived CSVs in control dir {args.control_run_dir}")
            ctrl_art = (ca["gate_csv"], ca["features_csv"], ca["labels_csv"])
        res = evaluate_real_mt5_run(
            args.build,
            art["gate_csv"],
            art["features_csv"],
            art["labels_csv"],
            mt5_report_path=art["mt5_report"],
            tester_log_path=art["tester_log"],
            symbol_digits=args.symbol_digits,
            control_artifacts=ctrl_art,
        )
        if args.out_json:
            atomic_write_text(args.out_json, json.dumps(res, indent=2))
        print(json.dumps(res, indent=2))
        return 0 if res["overall_passed"] else 2

    if args.evaluate_mt5_suite:
        if not args.archive_root:
            ap.error("--evaluate-mt5-suite requires --archive-root")
        bdirs = {b: args.archive_root / b for b in BUILDS.keys()}
        ok_iso, iso_errs, iso_det = validate_run_archive_isolation(bdirs)
        suite_out: Dict[str, Any] = {
            "archive_isolation_passed": ok_iso,
            "archive_isolation_failures": iso_errs,
            "archive_isolation_details": iso_det,
            "builds": {},
        }
        if not ok_iso:
            print(json.dumps(suite_out, indent=2))
            return 2

        r0_art = locate_run_artifacts(bdirs["R0_CONTROL"], "R0_CONTROL")
        ctrl_tuple = (r0_art["gate_csv"], r0_art["features_csv"], r0_art["labels_csv"])
        all_ok = True
        for b in BUILDS.keys():
            ba = locate_run_artifacts(bdirs[b], b)
            res = evaluate_real_mt5_run(
                b,
                ba["gate_csv"],
                ba["features_csv"],
                ba["labels_csv"],
                mt5_report_path=ba["mt5_report"],
                tester_log_path=ba["tester_log"],
                symbol_digits=args.symbol_digits,
                control_artifacts=ctrl_tuple,
            )
            suite_out["builds"][b] = res
            if not res["overall_passed"]:
                all_ok = False
        suite_out["overall_passed"] = all_ok
        if args.out_json:
            atomic_write_text(args.out_json, json.dumps(suite_out, indent=2))
        print(json.dumps(suite_out, indent=2))
        return 0 if all_ok else 2

    if args.verify_prebacktest:
        repo_root = pathlib.Path(args.repo_root).resolve()
        s41_dir = repo_root / "FAM_Stage4_1_PreBacktest_Fix"
        res_dir = s41_dir / "results"
        val_dir = s41_dir / "validator"
        res_dir.mkdir(parents=True, exist_ok=True)
        val_dir.mkdir(parents=True, exist_ok=True)

        print("=== SUITE 1: FROZEN MQ5, 5 .SET FILES & 5 PINNED .INI CERTIFICATION (Items #1 & #12) ===")
        s1 = verify_frozen_stage4_artifacts_and_ini(repo_root)
        print(f"  MQ5 unchanged: {s1['mq5_unchanged_certified']} | All .set unchanged: {all(v['unchanged'] for v in s1['set_checks'].values())} | All .ini pinned (2014.01.01..2026.08.21, Forward=No): {all(v['passed'] for v in s1['ini_checks'].values())}")

        print("=== SUITE 2: REPO HISTORICAL CloseDT REFERENCE, SETUPID RECONCILIATION & PYTHON EMULATION PARITY (Items #2, #3, #5, #6, #7, #8, #9, #10) ===")
        s2 = run_repo_historical_reference_and_reconciliation(repo_root, res_dir)
        print(f"  R0 CloseDT MaxDD = ${s2['r0_closedt_maxdd_usd']:.2f} (Exact $1,080.89 match: {s2['r0_reproduces_1080_89_exact']})")
        print(f"  R1 SetupID Reconciliation: 1,071 ($2,911.52) -> 1,069 ($2,907.44), exact diff = -$4.08 ({', '.join(s2['r1_reconciliation']['setup_ids'])})")
        print(f"  Python Emulation Parity ONLY: {s2['python_emulation_parity']['total_evaluations']} evals, {s2['python_emulation_parity']['total_mismatches']} mismatches | Real MT5 Status: {s2['python_emulation_parity']['real_mql5_mt5_parity_status']}")

        print("=== SUITE 3: UNIT & ADVERSARIAL REGRESSION TESTS (ALL 12 AUDIT ITEMS) ===")
        s3 = run_unit_and_adversarial_tests(repo_root, res_dir)
        print(f"  Tests passed: {s3['passed_tests']}/{s3['total_tests']}")

        overall = bool(s1["passed"] and s2["r0_reproduces_1080_89_exact"] and s2["python_emulation_parity"]["passed"] and s3["passed"])
        summary = {
            "validator_version": "4.1.0",
            "reused_base_validator": "FAM_Phase_5_4_MT5_Validation/validator_audit_v4/02_validate_p54_real_mt5_outputs_v4.py",
            "overall_passed": overall,
            "real_mql5_mt5_parity_status": "PENDING_REAL_MT5_COMPILATION_AND_BACKTEST",
            "pinned_mt5_environment": EXPECTED_MT5_ENVIRONMENT,
            "suite_1_frozen_artifacts_and_ini": s1,
            "suite_2_historical_and_emulation": s2,
            "suite_3_unit_and_adversarial_tests": s3,
        }
        atomic_write_text(val_dir / "validator_v4_1_summary.json", json.dumps(summary, indent=2))
        print(f"\nWrote atomic summary -> {val_dir / 'validator_v4_1_summary.json'}")
        print(f"OVERALL STAGE 4.1 PRE-BACKTEST VERIFICATION PASSED: {overall}")
        return 0 if overall else 1

    ap.print_help()
    return 0


if __name__ == "__main__":
    sys.exit(main())
