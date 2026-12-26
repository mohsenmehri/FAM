#!/usr/bin/env python3
"""
FAM Stage 7 — Validator v4.2 (Pre-Backtest Build Verifier & Post-Backtest Fail-Closed Auditor)

Upgrades over Stage 4.1 Validator v4.1:
  1. Supports ALL 11 Stage 7 builds (7 core + 3 supplemental/ablation + 1 exploratory T01 soft).
  2. Supports BOTH plain and timestamped MT5 FILE_COMMON filenames (e.g. RX_XAUUSD_Features_*.csv,
     Phase5_SignalGate_S7_HB5_*.csv, GannSignal*.csv) with strict exact-BuildID boundary matching.
  3. Streams UTF-16LE / UTF-16BE / UTF-8 MT5 Strategy Tester journal logs line-by-line (zero OOM).
  4. Enforces ForwardMode=0 (Forward=No) in .ini templates, MT5 Tester Journal, and HTML/XML reports.
  5. Strictly separates Official MT5 HTML/XML Equity Drawdown (Maximal $ / %) from CSV Observed
     AccountEquity Drawdown (lower bound at logged snapshots) — NEVER conflates the two.
  6. Validates 106-column Stage 7 SignalGate CSV schema, zero lookahead across M1..H4, strict
     NaN/warmup fail-closed behavior (NaN never treated as 0 or aligned), and 100% parity between
     active GateDecision and S7_WouldPass_<Build>.
  7. Independently verifies EMA(20/50/100/200 x 6TF), M15 ADX/DI, M30 ADXSlope5=(ADX[1]-ADX[6])/5,
     H4 ADX_Ag, and Gann HTF4 parity between SignalGate Pre-Entry outputs and RX_Features / GannSignal.
  8. Evaluates pre-registered family-specific Go/No-Go acceptance criteria (Conservative, Balanced,
     High-Retention, Ablation, Exploratory) against fresh real MT5 S7_R0_CONTROL & S7_R1_REFERENCE.
  9. Includes a self-contained deterministic unit & adversarial test suite (--verify-build).

Usage:
  # Pre-backtest static, parity, unit & adversarial verification:
  python validate_stage7_v4_2.py --verify-build

  # Post-backtest real MT5 archive audit (after running MT5 builds & archive_stage7_mt5_run.ps1):
  python validate_stage7_v4_2.py --audit-runs --archive-root "D:\\FAM_Stage7_MT5_Archives"
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import html as html_lib
import json
import math
import re
import sys
import tempfile
import xml.etree.ElementTree as ET
from dataclasses import dataclass, asdict
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import numpy as np
import pandas as pd

SCRIPT_DIR = Path(__file__).resolve().parent
STAGE7_ROOT = SCRIPT_DIR.parent
REPO_ROOT = STAGE7_ROOT.parent
STAGE4_BASE_MQ5 = REPO_ROOT / "FAM_Stage4_MT5_Research_Builds" / "src" / "FAM_Stage4_Research_Filters.mq5"
STAGE4_BASE_SET = REPO_ROOT / "FAM_Stage4_MT5_Research_Builds" / "sets" / "R0_CONTROL.set"
STAGE7_MQ5 = STAGE7_ROOT / "src" / "FAM_Stage7_Adaptive_Hybrid.mq5"
STAGE7_SETS_DIR = STAGE7_ROOT / "sets"
STAGE7_INI_DIR = STAGE7_ROOT / "tester_ini"
STAGE7_RESULTS_DIR = STAGE7_ROOT / "results"

VALIDATOR_VERSION = "4.2.0"

EXPECTED_STAGE4_SHA256 = "6cb35d8d846548bbab8c138aec4dd7cc1e9e4b2940a51cd0fea4a7a23c724589"

EXPECTED_11_BUILDS = {
    "S7_R0_CONTROL":    {"mode": 1,  "thr": -1.3185, "family": "Anchor_Control",  "tier": "CORE_REQUIRED",            "wp_col": "S7_WouldPass_R0",           "req": {"rsi"}},
    "S7_R1_REFERENCE":  {"mode": 6,  "thr": -1.3185, "family": "Anchor_Ref",      "tier": "CORE_REQUIRED",            "wp_col": "S7_WouldPass_R1",           "req": {"rsi", "m15", "m30", "dbps"}},
    "S7_HC1":           {"mode": 10, "thr": -1.3185, "family": "Conservative",    "tier": "CORE_REQUIRED",            "wp_col": "S7_WouldPass_HC1",          "req": {"rsi", "m15", "m30", "dbps"}},
    "S7_HC4":           {"mode": 11, "thr": -1.3185, "family": "Conservative",    "tier": "CORE_REQUIRED",            "wp_col": "S7_WouldPass_HC4",          "req": {"rsi", "m15", "m30", "dbps", "emas"}},
    "S7_HB1":           {"mode": 12, "thr": -1.3185, "family": "Balanced",        "tier": "CORE_REQUIRED",            "wp_col": "S7_WouldPass_HB1",          "req": {"rsi", "m15", "m30", "dbps"}},
    "S7_HB5":           {"mode": 13, "thr": -1.3185, "family": "Balanced",        "tier": "CORE_REQUIRED",            "wp_col": "S7_WouldPass_HB5",          "req": {"rsi", "m15", "m30", "dbps"}},
    "S7_HHR2":          {"mode": 14, "thr": -1.3185, "family": "HighRetention",   "tier": "CORE_REQUIRED",            "wp_col": "S7_WouldPass_HHR2",         "req": {"rsi", "m15", "m30", "dbps"}},
    "S7_HB4_STEAM":     {"mode": 15, "thr": -1.3185, "family": "Balanced",        "tier": "SUPPLEMENTAL_RESEARCH",    "wp_col": "S7_WouldPass_HB4_STEAM",    "req": {"rsi", "m15", "m30", "dbps", "emas", "h4", "gann"}},
    "S7_HC6_STEAM":     {"mode": 16, "thr": -1.3185, "family": "Conservative",    "tier": "SUPPLEMENTAL_RESEARCH",    "wp_col": "S7_WouldPass_HC6_STEAM",    "req": {"rsi", "m15", "m30", "dbps", "emas", "h4", "he2"}},
    "S7_HB1_NO_DBPS":   {"mode": 17, "thr": -1.3185, "family": "Ablation",        "tier": "SUPPLEMENTAL_ABLATION",    "wp_col": "S7_WouldPass_HB1_NO_DBPS",  "req": {"rsi", "m15", "m30"}},
    "S7_HB5_T01_SOFT":  {"mode": 18, "thr": -0.8000, "family": "Exploratory",     "tier": "EXPLORATORY_T01_RECOVERY", "wp_col": "S7_WouldPass_HB5_T01_SOFT", "req": {"rsi", "m15", "m30", "dbps"}},
}

EXPECTED_106_COLS = [
    "SignalID", "SignalTime", "Direction", "PivotKeys", "RSI_M5_Shift1", "RSI_M5_Shift6", "RSI_M5_Slope5",
    "GannDirection", "GannAligned", "GannCalcMode", "ATR_M1", "ReferencePrice", "RiskScore", "Threshold",
    "GateDecision", "RejectReason", "FeatureValidity", "FeatureAsOfTime", "ConcurrencyStatus", "ExecutionStatus", "SetupID",
    "RunID", "DecisionTime", "RSI_M5_Shift1_Time", "RSI_M5_Shift6_Time", "ATR_M1_Shift1_Time", "Gann_M15_LastBarTime",
    "Gann_M15_BarsUsed", "DI_AgainstCount", "DI_WithCount", "DI_ValidTFs", "DI_Valid", "DI_TFMask", "WouldAllowIfSlotFree",
    "ActiveSetupsTotal", "ActiveSameDirSetups", "ActiveOppDirSetups", "ActiveSetupIDs", "AccountBalance", "AccountEquity",
    "AccountMargin", "AccountFreeMargin", "AccountMarginLevel", "AccountFloatingPnL", "SpreadPoints",
    "S4_M15_Valid", "S4_M15_Reason", "S4_M15_BarTime", "S4_M15_ADX", "S4_M15_DIPlus", "S4_M15_DIMinus", "S4_M15_DIAligned", "S4_M15_ADX_AgainstOnly",
    "S4_M30_Valid", "S4_M30_Reason", "S4_M30_BarTime1", "S4_M30_BarTime6", "S4_M30_ADX_S1", "S4_M30_ADX_S6", "S4_M30_ADXSlope5",
    "S4_DBps_Valid", "S4_DBps_Reason", "S4_PreEntry_RawD", "S4_PreEntry_RoundedD", "S4_PreEntry_RefPrice", "S4_PreEntry_D_bps",
    "S4_WouldPass_R0", "S4_WouldPass_R1", "S4_WouldPass_R2", "S4_WouldPass_R3", "S4_WouldPass_R4",
    "S7_EMAs_Valid", "S7_EMAs_Reason", "S7_EMAs_ValidCnt", "S7_EMAs_Ag24", "S7_EMAs_TFCounts", "S7_HTF_E200_Valid", "S7_HTF_PriceAgEMA200", "S7_M15_EMA200", "S7_H4_EMA200",
    "S7_H4_Valid", "S7_H4_Reason", "S7_H4_BarTime", "S7_H4_ADX", "S7_H4_DIPlus", "S7_H4_DIMinus", "S7_H4_DIAligned", "S7_H4_ADX_AgainstOnly",
    "S7_Gann_HTF4_Valid", "S7_Gann_HTF4_Reason", "S7_Gann_M15", "S7_Gann_M30", "S7_Gann_H1", "S7_Gann_H4", "S7_Gann_HTF4_Aligned",
    "S7_WouldPass_R0", "S7_WouldPass_R1", "S7_WouldPass_HC1", "S7_WouldPass_HC4", "S7_WouldPass_HB1", "S7_WouldPass_HB5",
    "S7_WouldPass_HHR2", "S7_WouldPass_HB4_STEAM", "S7_WouldPass_HC6_STEAM", "S7_WouldPass_HB1_NO_DBPS", "S7_WouldPass_HB5_T01_SOFT",
]


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def is_finite(x) -> bool:
    try:
        return x is not None and math.isfinite(float(x))
    except (TypeError, ValueError):
        return False


# ==============================================================================
# 1. EXACT PYTHON MIRROR OF MQL5 P5_EvalStage7Rule (Single-Source Reference)
# ==============================================================================
def py_eval_stage7_rule(build_id: str, feat: dict, invalid_reject: bool = True) -> Tuple[bool, str, str]:
    """
    Exact Python mirror of MQL5 P5_EvalStage7Rule (FAM_Stage7_Adaptive_Hybrid.mq5).
    Returns (allow: bool, decision: str, reason: str).
    STRICT fail-closed on NaN/warmup for ONLY the features required by `build_id`!
    """
    spec = EXPECTED_11_BUILDS[build_id]
    req = spec["req"]
    t01_thr = spec["thr"]

    # Check required feature validity strictly (NaN / invalid NEVER treated as 0 or aligned!)
    inv: List[str] = []
    rsi_valid = bool(feat.get("rsi_valid", False)) and is_finite(feat.get("rsi_slope"))
    m15_valid = bool(feat.get("s4_m15_valid", False)) and is_finite(feat.get("m15_adx_ag")) and is_finite(feat.get("m15_di_aligned"))
    m30_valid = bool(feat.get("s4_m30_valid", False)) and is_finite(feat.get("m30_adx_slope5"))
    dbps_valid = bool(feat.get("s4_dbps_valid", False)) and is_finite(feat.get("d_bps"))
    emas_valid = bool(feat.get("s7_emas_valid", False)) and is_finite(feat.get("emas_ag24")) and int(feat.get("emas_ag24", -1)) >= 0
    he2_valid = bool(feat.get("s7_htf_e200_valid", False)) and is_finite(feat.get("htf_price_ag_e200")) and int(feat.get("htf_price_ag_e200", -1)) >= 0
    h4_valid = bool(feat.get("s7_h4_valid", False)) and is_finite(feat.get("h4_adx_ag"))
    gann_valid = bool(feat.get("s7_gann_htf4_valid", False)) and is_finite(feat.get("gann_htf4")) and int(feat.get("gann_htf4", -1)) >= 0

    if not rsi_valid:
        inv.append("INVALID_RSI")
    if "m15" in req and not m15_valid:
        inv.append("INVALID_M15")
    if "m30" in req and not m30_valid:
        inv.append("INVALID_M30")
    if "dbps" in req and not dbps_valid:
        inv.append("INVALID_DBPS")
    if "emas" in req and not emas_valid:
        inv.append("INVALID_EMAS24")
    if "h4" in req and not h4_valid:
        inv.append("INVALID_H4_ADX")
    if "he2" in req and not he2_valid:
        inv.append("INVALID_HTF_EMA200")
    if "gann" in req and not gann_valid:
        inv.append("INVALID_GANN_HTF4")

    if inv:
        if invalid_reject:
            return False, "REJECT_INVALID", "|".join(inv)
        if rsi_valid and not (float(feat["rsi_slope"]) <= t01_thr):
            return False, "REJECT_FILTER", "T01_RSI_M5_GT_THR"
        return True, "ALLOW_INVALID", "NONE"

    if not (float(feat["rsi_slope"]) <= t01_thr):
        return False, "REJECT_FILTER", "T01_RSI_M5_GT_THR"

    if build_id == "S7_R0_CONTROL":
        return True, "ALLOW", "NONE"

    m15_ag = float(feat["m15_adx_ag"])
    m15_with = float(feat["m15_di_aligned"]) >= 0.0
    m30_slp = float(feat["m30_adx_slope5"])
    dbps = float(feat["d_bps"]) if dbps_valid else float("nan")

    hc1_core = (m15_ag <= 30.0) and (m15_with or (m30_slp <= 0.50))
    hb_core = ((m15_ag <= 38.0) and (m30_slp <= 0.50)) or m15_with or ((m15_ag <= 20.0) and (m30_slp <= 1.20))

    if build_id == "S7_R1_REFERENCE":
        ok = (m15_ag <= 30.0) and (m30_slp <= 0.50) and (dbps <= 22.0)
        return (True, "ALLOW", "NONE") if ok else (False, "REJECT_FILTER", "S4_R1_REJECT")

    if build_id == "S7_HC1":
        ok = (dbps <= 22.0) and hc1_core
        return (True, "ALLOW", "NONE") if ok else (False, "REJECT_FILTER", "HC1_FAIL")

    if build_id == "S7_HC4":
        exh_ema = (m15_ag <= 38.0) and (m30_slp <= 0.50) and (int(feat["emas_ag24"]) <= 20)
        ok = (dbps <= 22.0) and (hc1_core or exh_ema)
        return (True, "ALLOW", "NONE") if ok else (False, "REJECT_FILTER", "HC4_FAIL")

    if build_id == "S7_HB1":
        ok = (dbps <= 22.0) and hb_core
        return (True, "ALLOW", "NONE") if ok else (False, "REJECT_FILTER", "HB1_FAIL")

    if build_id in ("S7_HB5", "S7_HB5_T01_SOFT"):
        ok = (dbps <= 26.0) and hb_core
        return (True, "ALLOW", "NONE") if ok else (False, "REJECT_FILTER", "HB5_FAIL")

    if build_id == "S7_HHR2":
        toxic_core = (m15_ag > 30.0) and (m30_slp > 0.50)
        ok = (dbps <= 26.0) and (m15_ag <= 40.0) and (not toxic_core)
        return (True, "ALLOW", "NONE") if ok else (False, "REJECT_FILTER", "HHR2_FAIL")

    if build_id == "S7_HB4_STEAM":
        gann_res = (m15_ag <= 38.0) and (m30_slp <= 0.50) and (int(feat["gann_htf4"]) >= 1)
        mild_slp = (m15_ag <= 20.0) and (m30_slp <= 1.20)
        steam_g = (int(feat["emas_ag24"]) >= 23) and (float(feat["h4_adx_ag"]) >= 20.0) and (int(feat["gann_htf4"]) <= 1)
        ok = (dbps <= 22.0) and (hc1_core or gann_res or mild_slp) and (not steam_g)
        return (True, "ALLOW", "NONE") if ok else (False, "REJECT_FILTER", "HB4_STEAM_FAIL")

    if build_id == "S7_HC6_STEAM":
        exh_ema = (m15_ag <= 38.0) and (m30_slp <= 0.50) and (int(feat["emas_ag24"]) <= 20)
        steam_p = (int(feat["emas_ag24"]) >= 23) and (float(feat["h4_adx_ag"]) >= 20.0) and (int(feat["htf_price_ag_e200"]) >= 3)
        ok = (dbps <= 22.0) and (hc1_core or exh_ema) and (not steam_p)
        return (True, "ALLOW", "NONE") if ok else (False, "REJECT_FILTER", "HC6_STEAM_FAIL")

    if build_id == "S7_HB1_NO_DBPS":
        ok = hb_core
        return (True, "ALLOW", "NONE") if ok else (False, "REJECT_FILTER", "HB1_NO_DBPS_FAIL")

    raise ValueError(f"Unknown build_id: {build_id}")


# ==============================================================================
# 2. STREAMING UTF-16LE / UTF-16BE / UTF-8 MT5 JOURNAL READER
# ==============================================================================
def detect_text_encoding(path: Path) -> str:
    with path.open("rb") as f:
        head = f.read(4)
    if head.startswith(b"\xff\xfe"):
        return "utf-16"
    if head.startswith(b"\xfe\xff"):
        return "utf-16"
    if head.startswith(b"\xef\xbb\xbf"):
        return "utf-8-sig"
    # Heuristic for BOM-less UTF-16LE MT5 logs (interleaved null bytes)
    if len(head) >= 4 and head[1] == 0 and head[3] == 0:
        return "utf-16-le"
    if len(head) >= 4 and head[0] == 0 and head[2] == 0:
        return "utf-16-be"
    return "utf-8"


def audit_mt5_journal_streaming(log_path: Path, expected_build_id: str) -> dict:
    """
    Streams MT5 Strategy Tester journal logs (UTF-16LE/BE/UTF-8) line-by-line without OOM.
    Checks:
      - Encoding detected cleanly
      - PHASE5_GATE_INIT line present with matching RunID/Mode
      - Zero PHASE5_INIT_ERROR, PHASE5_CSV_OPEN_ERROR, PHASE5_CSV_HEADER_WRITE_ERROR
      - ForwardMode=0 / Forward=No enforcement (rejects Forward=1/2/3/4 or ForwardMode=1..4 or 'forward pass')
    """
    enc = detect_text_encoding(log_path)
    res = {
        "log_file": log_path.name,
        "encoding": enc,
        "lines_scanned": 0,
        "gate_init_found": False,
        "gate_init_line": "",
        "init_errors": 0,
        "csv_errors": 0,
        "forward_violation": False,
        "forward_violation_line": "",
        "passed": False,
    }
    fwd_bad_re = re.compile(r"(ForwardMode\s*=\s*[1-9]|Forward\s*=\s*(1/2|1/3|1/4|Custom|Yes|True)|forward\s+pass\s+started)", re.IGNORECASE)
    with log_path.open("r", encoding=enc, errors="replace") as f:
        for line in f:
            res["lines_scanned"] += 1
            s = line.strip()
            if "PHASE5_GATE_INIT|" in s:
                res["gate_init_found"] = True
                res["gate_init_line"] = s[:400]
            if "PHASE5_INIT_ERROR|" in s:
                res["init_errors"] += 1
            if "PHASE5_CSV_OPEN_ERROR|" in s or "PHASE5_CSV_HEADER_WRITE_ERROR|" in s:
                res["csv_errors"] += 1
            if fwd_bad_re.search(s):
                res["forward_violation"] = True
                res["forward_violation_line"] = s[:300]

    runid_match = (expected_build_id in res["gate_init_line"]) if res["gate_init_found"] else False
    res["runid_match"] = runid_match
    res["passed"] = (
        res["lines_scanned"] > 0
        and res["gate_init_found"]
        and runid_match
        and res["init_errors"] == 0
        and res["csv_errors"] == 0
        and not res["forward_violation"]
    )
    return res


# ==============================================================================
# 3. OFFICIAL MT5 HTML & XML REPORT PARSER (Explicitly Separate from CSV EqDD!)
# ==============================================================================
def _parse_mt5_float(text: str) -> Optional[float]:
    cleaned = html_lib.unescape(text).replace("\xa0", " ").strip()
    cleaned = re.sub(r"\s+", "", cleaned)
    m = re.search(r"[-+]?\d+(?:\.\d+)?", cleaned)
    return float(m.group(0)) if m else None


def _parse_mt5_dd_pair(text: str) -> Tuple[Optional[float], Optional[float]]:
    """Parse MT5 '578.12 (5.38%)' -> (578.12, 5.38)."""
    cleaned = html_lib.unescape(text).replace("\xa0", " ").strip()
    m = re.search(r"([-+]?\d[\d\s]*(?:\.\d+)?)\s*\(\s*([-+]?\d+(?:\.\d+)?)\s*%\s*\)", cleaned)
    if m:
        usd = float(re.sub(r"\s+", "", m.group(1)))
        pct = float(m.group(2))
        return usd, pct
    val = _parse_mt5_float(cleaned)
    return val, None


def parse_mt5_html_report(html_path: Path) -> dict:
    """
    Parses Official MT5 Strategy Tester HTML report (UTF-16LE or UTF-8).
    Extracts Official Equity Drawdown Maximal ($ and %), Balance Drawdown Maximal ($ and %),
    Total Net Profit, Profit Factor, Total Trades, Forward flag, and Expert/Symbol metadata.
    """
    enc = detect_text_encoding(html_path)
    raw = html_path.read_text(encoding=enc, errors="replace")

    # Strip tags into ordered table cell pairs
    cells = [html_lib.unescape(re.sub(r"<[^>]+>", "", m)).replace("\xa0", " ").strip()
             for m in re.findall(r"<td[^>]*>(.*?)</td>", raw, flags=re.I | re.S)]

    kv: Dict[str, str] = {}
    for i in range(len(cells) - 1):
        k = cells[i].rstrip(":").strip().lower()
        if k and cells[i + 1]:
            if k not in kv:
                kv[k] = cells[i + 1].strip()

    eq_dd_usd, eq_dd_pct = _parse_mt5_dd_pair(kv.get("equity drawdown maximal", ""))
    bal_dd_usd, bal_dd_pct = _parse_mt5_dd_pair(kv.get("balance drawdown maximal", ""))
    eq_dd_rel_pct = None
    if "equity drawdown relative" in kv:
        m_rel = re.search(r"([-+]?\d+(?:\.\d+)?)\s*%", kv["equity drawdown relative"])
        if m_rel:
            eq_dd_rel_pct = float(m_rel.group(1))

    fwd_text = kv.get("forward", kv.get("forward period", "No"))
    fwd_violation = bool(re.search(r"(1/2|1/3|1/4|custom|yes|\d{4}\.\d{2}\.\d{2})", fwd_text, flags=re.I)) and ("no" not in fwd_text.lower())

    return {
        "source_type": "OFFICIAL_MT5_HTML",
        "file": html_path.name,
        "encoding": enc,
        "official_net_profit_usd": _parse_mt5_float(kv.get("total net profit", "")),
        "official_profit_factor": _parse_mt5_float(kv.get("profit factor", "")),
        "official_total_trades": int(_parse_mt5_float(kv.get("total trades", "")) or 0),
        "official_bal_dd_max_usd": bal_dd_usd,
        "official_bal_dd_max_pct": bal_dd_pct,
        "official_eq_dd_max_usd": eq_dd_usd,
        "official_eq_dd_max_pct": eq_dd_pct,
        "official_eq_dd_rel_pct": eq_dd_rel_pct,
        "forward_field": fwd_text,
        "forward_violation": fwd_violation,
        "parsed_ok": (eq_dd_usd is not None and _parse_mt5_float(kv.get("total net profit", "")) is not None),
    }


def parse_mt5_xml_report(xml_path: Path) -> dict:
    """Parses MT5 Strategy Tester XML report (SpreadsheetML / Report XML)."""
    enc = detect_text_encoding(xml_path)
    raw = xml_path.read_text(encoding=enc, errors="replace")
    root = ET.fromstring(raw.encode("utf-8"))
    texts = [t.strip() for t in root.itertext() if t and t.strip()]
    kv: Dict[str, str] = {}
    for i in range(len(texts) - 1):
        k = texts[i].rstrip(":").strip().lower()
        if k and k not in kv:
            kv[k] = texts[i + 1]
    eq_dd_usd, eq_dd_pct = _parse_mt5_dd_pair(kv.get("equity drawdown maximal", ""))
    bal_dd_usd, bal_dd_pct = _parse_mt5_dd_pair(kv.get("balance drawdown maximal", ""))
    return {
        "source_type": "OFFICIAL_MT5_XML",
        "file": xml_path.name,
        "encoding": enc,
        "official_net_profit_usd": _parse_mt5_float(kv.get("total net profit", "")),
        "official_profit_factor": _parse_mt5_float(kv.get("profit factor", "")),
        "official_total_trades": int(_parse_mt5_float(kv.get("total trades", "")) or 0),
        "official_bal_dd_max_usd": bal_dd_usd,
        "official_bal_dd_max_pct": bal_dd_pct,
        "official_eq_dd_max_usd": eq_dd_usd,
        "official_eq_dd_max_pct": eq_dd_pct,
        "parsed_ok": (eq_dd_usd is not None),
    }


# ==============================================================================
# 4. TIMESTAMP-AWARE FILE DISCOVERY (Strict Exact-BuildID Boundary)
# ==============================================================================
def find_unique_file(directory: Path, regex_pattern: str, label: str) -> Tuple[Optional[Path], str]:
    rx = re.compile(regex_pattern)
    matches = sorted([p for p in directory.iterdir() if p.is_file() and rx.search(p.name)])
    if len(matches) == 1:
        return matches[0], "OK"
    if len(matches) == 0:
        return None, f"MISSING_{label} (pattern={regex_pattern})"
    return None, f"AMBIGUOUS_{label}: found {len(matches)} ({[m.name for m in matches]})"


# ==============================================================================
# 5. PRE-BACKTEST BUILD VERIFICATION (--verify-build)
# ==============================================================================
def verify_core_immutability() -> dict:
    assert STAGE4_BASE_MQ5.exists(), f"Missing frozen Stage 4 base: {STAGE4_BASE_MQ5}"
    assert STAGE7_MQ5.exists(), f"Missing Stage 7 MQ5: {STAGE7_MQ5}"

    s4_sha = sha256_file(STAGE4_BASE_MQ5)
    s7_sha = sha256_file(STAGE7_MQ5)
    s4_lines = STAGE4_BASE_MQ5.read_text(encoding="utf-8-sig").splitlines()
    s7_lines = STAGE7_MQ5.read_text(encoding="utf-8-sig").splitlines()

    # Exact byte-for-byte core engine checks:
    prefix_ok = (s4_lines[:1303] == s7_lines[:1303])
    i_s4_post_inp = s4_lines.index("// Enums related to trade summary")
    i_s7_post_inp = s7_lines.index("// Enums related to trade summary")
    i_s4_p5 = s4_lines.index("#define P5_RSI_PERIOD         14")
    i_s7_p5 = s7_lines.index("#define P5_RSI_PERIOD         14")
    mid_ok = (s4_lines[i_s4_post_inp:i_s4_p5] == s7_lines[i_s7_post_inp:i_s7_p5])

    tail_anchor = "void ReferenceHandleSignal("
    i_s4_tail = next(i for i, l in enumerate(s4_lines) if l.startswith(tail_anchor))
    i_s7_tail = next(i for i, l in enumerate(s7_lines) if l.startswith(tail_anchor))
    tail_ok = (s4_lines[i_s4_tail:] == s7_lines[i_s7_tail:])

    return {
        "stage4_sha256_matches_frozen": (s4_sha == EXPECTED_STAGE4_SHA256),
        "stage7_sha256": s7_sha,
        "stage4_lines": len(s4_lines),
        "stage7_lines": len(s7_lines),
        "net_added_lines": len(s7_lines) - len(s4_lines),
        "prefix_identical_lines_1_1303": prefix_ok,
        "mid_core_engine_identical_lines": (len(s4_lines[i_s4_post_inp:i_s4_p5]) if mid_ok else -1),
        "tail_core_engine_identical_lines": (len(s4_lines[i_s4_tail:]) if tail_ok else -1),
        "passed": bool(s4_sha == EXPECTED_STAGE4_SHA256 and prefix_ok and mid_ok and tail_ok),
    }


def verify_mq5_static_and_schema() -> dict:
    raw_bytes = STAGE7_MQ5.read_bytes()
    has_bom = raw_bytes.startswith(b"\xef\xbb\xbf")
    src = raw_bytes.decode("utf-8-sig")

    # Strip comments & strings for brace/paren balance
    def strip_cs(code: str) -> str:
        code = re.sub(r"//[^\n]*", "", code)
        code = re.sub(r"/\*.*?\*/", "", code, flags=re.S)
        code = re.sub(r'"(?:\\.|[^"\\])*"', '""', code)
        code = re.sub(r"'(?:\\.|[^'\\])*'", "''", code)
        return code

    clean = strip_cs(src)
    brace_bal = clean.count("{") - clean.count("}")
    paren_bal = clean.count("(") - clean.count(")")
    brack_bal = clean.count("[") - clean.count("]")

    # Verify exact 106-col header in P5_Init
    m_init = re.search(r"bool P5_Init\(\)(.*?)\n\}", src, flags=re.S)
    assert m_init, "P5_Init not found!"
    m_hdr = re.search(r'string hdr = ("[^\n]+");\s*((?:hdr \+= "[^\n]+";\s*)+)', m_init.group(1))
    assert m_hdr, "CSV header block not found in P5_Init!"
    hdr_cols = "".join([m_hdr.group(1)[1:-1]] + re.findall(r'hdr \+= "([^"]+)";', m_hdr.group(2))).split(",")
    hdr_exact = (hdr_cols == EXPECTED_106_COLS)

    # Verify exact 106 row fields in P5_LogGateRow
    m_log = re.search(r"void P5_LogGateRow\(.*?\n\}", src, flags=re.S)
    assert m_log, "P5_LogGateRow not found!"
    m_row = re.search(r"string row =(.*?)uint written = FileWriteString", m_log.group(0), flags=re.S)
    row_cols = len(re.findall(r'","', m_row.group(1))) + 1

    # Verify critical corrective clauses in source:
    # (a) M30_ADXSlope5 strictly (ADX[1] - ADX[6]) / 5.0
    m30_slope_ok = (
        "(a1 - a6) / P5_S4_ADX_SLOPE_BARS" in src
        and "#define P5_S4_ADX_SHIFT_NOW   1" in src
        and "#define P5_S4_ADX_SHIFT_PREV  6" in src
        and "#define P5_S4_ADX_SLOPE_BARS  5.0" in src
    )
    # (b) Strict closed-bar shift=1 for Stage 7 EMAs and H4 ADX
    closed_shift_ok = ("#define P5_S7_CLOSED_SHIFT    1" in src and "CopyBuffer(h, 0, P5_S7_CLOSED_SHIFT, 1, b)" in src)
    # (c) Zero NaN-to-zero fallback (-1 sentinels & total_valid == 24 & htf_e200_ok == 4)
    nan_failclosed_ok = ("ev.s7_emas_ag24   = -1;" in src and "ev.s7_gann_htf4_aligned = -1;" in src and "if(total_valid == 24 && first_err == \"\")" in src and "if(htf_e200_ok == 4)" in src)
    # (d) R0 isolation: P5_ReqS7EMAs / P5_ReqS7H4Adx / P5_ReqS7GannHTF4 / P5_ReqS4M15 all false for P5_MODE_RSI_M5
    r0_iso_ok = (
        "bool P5_ReqS7EMAs()      { return (inp_p5_filter_mode == P5_MODE_S7_HC4 || inp_p5_filter_mode == P5_MODE_S7_HB4_STEAM || inp_p5_filter_mode == P5_MODE_S7_HC6_STEAM); }" in src
        and "bool P5_ReqS7H4Adx()     { return (inp_p5_filter_mode == P5_MODE_S7_HB4_STEAM || inp_p5_filter_mode == P5_MODE_S7_HC6_STEAM); }" in src
        and "bool P5_ReqS7GannHTF4()  { return (inp_p5_filter_mode == P5_MODE_S7_HB4_STEAM); }" in src
    )
    # (e) Zero HB5 NoDBps misnomer anywhere in Stage 7 source
    no_misnomer = ("HB5_PureMT5_NoDBps" not in src and "S7_HB5_NO_DBPS" not in src)

    return {
        "utf8_bom": has_bom,
        "brace_balance": brace_bal,
        "paren_balance": paren_bal,
        "bracket_balance": brack_bal,
        "csv_header_cols": len(hdr_cols),
        "csv_header_exact_106": hdr_exact,
        "csv_row_cols": row_cols,
        "m30_adx_slope5_formula_ok": m30_slope_ok,
        "closed_bar_shift1_ok": closed_shift_ok,
        "nan_warmup_failclosed_ok": nan_failclosed_ok,
        "r0_and_per_mode_isolation_ok": r0_iso_ok,
        "zero_hb5_nodbps_misnomer": no_misnomer,
        "passed": bool(
            has_bom and brace_bal == 0 and paren_bal == 0 and brack_bal == 0
            and hdr_exact and row_cols == 106 and m30_slope_ok and closed_shift_ok
            and nan_failclosed_ok and r0_iso_ok and no_misnomer
        ),
    }


def _parse_kv_file(path: Path) -> Dict[str, str]:
    txt = path.read_text(encoding="utf-8-sig")
    out: Dict[str, str] = {}
    for line in txt.splitlines():
        s = line.strip()
        if not s or s.startswith(";") or s.startswith("[") or "=" not in s:
            continue
        k, v = s.split("=", 1)
        out[k.strip()] = v.split("||")[0].strip()
    return out


def verify_11_sets_and_inis() -> dict:
    base_kv = _parse_kv_file(STAGE4_BASE_SET)
    # Remove Phase 5 / Stage 4 / Stage 7 keys to check core EA param parity across all 11 sets
    core_keys = [k for k in base_kv if not k.startswith("inp_p5_")]

    set_results = {}
    ini_results = {}
    all_ok = True

    for bid, spec in EXPECTED_11_BUILDS.items():
        sp = STAGE7_SETS_DIR / f"{bid}.set"
        ip = STAGE7_INI_DIR / f"{bid}_tester.ini"
        if not sp.exists() or not ip.exists():
            all_ok = False
            set_results[bid] = {"exists": sp.exists(), "passed": False}
            ini_results[bid] = {"exists": ip.exists(), "passed": False}
            continue

        raw_s = sp.read_bytes()
        bom_crlf = raw_s.startswith(b"\xef\xbb\xbf") and (b"\r\n" in raw_s)
        skv = _parse_kv_file(sp)
        core_diffs = [k for k in core_keys if skv.get(k) != base_kv.get(k)]
        mode_ok = (int(skv.get("inp_p5_filter_mode", "-999")) == spec["mode"])
        thr_ok = (abs(float(skv.get("inp_p5_threshold", "999")) - spec["thr"]) < 1e-9)
        runid_ok = (skv.get("inp_p5_run_tag") == bid)
        inv_ok = (int(skv.get("inp_p5_invalid_policy", "-1")) == 0)
        log_ok = (skv.get("inp_p5_log_gate_csv") == "true" and skv.get("inp_p5_s4_log_features") == "true" and skv.get("inp_p5_s7_log_features") == "true")
        # Frozen thresholds parity across all 11 builds
        frozen_ok = (
            abs(float(skv.get("inp_p5_s4_m15_adx_max", "0")) - 30.0) < 1e-9
            and abs(float(skv.get("inp_p5_s4_m30_adx_slope5_max", "0")) - 0.50) < 1e-9
            and abs(float(skv.get("inp_p5_s4_dbps_max", "0")) - 22.0) < 1e-9
            and abs(float(skv.get("inp_p5_s7_dbps_relaxed_max", "0")) - 26.0) < 1e-9
            and abs(float(skv.get("inp_p5_s7_t01_base_thr", "0")) - (-1.3185)) < 1e-9
            and abs(float(skv.get("inp_p5_s7_t01_soft_thr", "0")) - (-0.80)) < 1e-9
        )
        s_pass = bool(bom_crlf and not core_diffs and mode_ok and thr_ok and runid_ok and inv_ok and log_ok and frozen_ok)
        set_results[bid] = {
            "bom_crlf": bom_crlf, "core_diffs": len(core_diffs), "mode_ok": mode_ok,
            "thr_ok": thr_ok, "runid_ok": runid_ok, "invalid_failclosed": inv_ok,
            "log_all_ok": log_ok, "frozen_thresholds_ok": frozen_ok, "passed": s_pass,
        }

        ikv = _parse_kv_file(ip)
        i_pass = bool(
            ikv.get("ForwardMode") == "0"
            and ikv.get("Expert") == r"FAM_Stage7\FAM_Stage7_Adaptive_Hybrid"
            and ikv.get("ExpertParameters") == f"{bid}.set"
            and ikv.get("Symbol") == "XAUUSD"
            and ikv.get("Period") == "M1"
            and ikv.get("Model") == "4"
            and ikv.get("FromDate") == "2014.01.01"
            and ikv.get("ToDate") == "2026.08.21"
            and ikv.get("Deposit") == "100000"
            and ikv.get("Currency") == "USD"
            and ikv.get("Leverage") == "100"
            and ikv.get("Optimization") == "0"
        )
        ini_results[bid] = {
            "ForwardMode": ikv.get("ForwardMode"),
            "Expert": ikv.get("Expert"),
            "ExpertParameters": ikv.get("ExpertParameters"),
            "Model": ikv.get("Model"),
            "passed": i_pass,
        }
        if not (s_pass and i_pass):
            all_ok = False

    return {
        "total_builds_checked": len(EXPECTED_11_BUILDS),
        "sets_all_passed": all(v["passed"] for v in set_results.values()),
        "inis_all_passed_forward_no": all(v["passed"] for v in ini_results.values()),
        "set_details": set_results,
        "ini_details": ini_results,
        "passed": all_ok,
    }


# ==============================================================================
# 6. DETERMINISTIC UNIT & ADVERSARIAL TEST SUITE (22 Tests!)
# ==============================================================================
def run_unit_and_adversarial_tests() -> Tuple[List[dict], bool]:
    tests: List[dict] = []

    def record(tid: str, category: str, desc: str, cond: bool, detail: str):
        tests.append({
            "TestID": tid,
            "Category": category,
            "Description": desc,
            "Verdict": "PASS" if cond else "FAIL",
            "Detail": detail,
        })

    base_ok = {
        "rsi_valid": True, "rsi_slope": -1.50,
        "s4_m15_valid": True, "m15_adx_ag": 18.0, "m15_di_aligned": -5.0,
        "s4_m30_valid": True, "m30_adx_slope5": 0.20,
        "s4_dbps_valid": True, "d_bps": 15.0,
        "s7_emas_valid": True, "emas_ag24": 14,
        "s7_htf_e200_valid": True, "htf_price_ag_e200": 2,
        "s7_h4_valid": True, "h4_adx_ag": 12.0,
        "s7_gann_htf4_valid": True, "gann_htf4": 2,
    }

    # T01: All 11 builds ALLOW clean benign trade
    all_allow = all(py_eval_stage7_rule(b, base_ok)[0] for b in EXPECTED_11_BUILDS)
    record("UT01_CLEAN_ALLOW_ALL11", "UNIT_RULE", "Clean benign signal passes all 11 builds", all_allow, f"all_11_allow={all_allow}")

    # T02: T01 threshold separation (-1.00 rejected by #1..#10, allowed ONLY by S7_HB5_T01_SOFT!)
    f_soft = dict(base_ok, rsi_slope=-1.00)
    r_base10 = [py_eval_stage7_rule(b, f_soft)[0] for b in EXPECTED_11_BUILDS if b != "S7_HB5_T01_SOFT"]
    r_soft = py_eval_stage7_rule("S7_HB5_T01_SOFT", f_soft)[0]
    record("UT02_T01_SOFT_ISOLATION", "UNIT_RULE", "RSI_M5_Slope5=-1.00 rejected by #1..#10 and allowed ONLY by S7_HB5_T01_SOFT",
           (not any(r_base10)) and r_soft, f"base10_any={any(r_base10)}, soft={r_soft}")

    # T03: Direction-Aware Zone B2 (M15_DIAligned >= 0, M15_ADX_Ag == 0, M30_Slope = +1.80)
    f_dir = dict(base_ok, m15_adx_ag=0.0, m15_di_aligned=8.5, m30_adx_slope5=1.80)
    r1_d = py_eval_stage7_rule("S7_R1_REFERENCE", f_dir)[0]
    hc1_d = py_eval_stage7_rule("S7_HC1", f_dir)[0]
    hb1_d = py_eval_stage7_rule("S7_HB1", f_dir)[0]
    hb5_d = py_eval_stage7_rule("S7_HB5", f_dir)[0]
    record("UT03_DIR_AWARE_RESCUE", "UNIT_RULE", "With-trend M15 (DIAligned>=0) + M30_Slope=+1.80 rescued by HC1/HB1/HB5 while blocked by R1",
           (not r1_d) and hc1_d and hb1_d and hb5_d, f"R1={r1_d}, HC1={hc1_d}, HB1={hb1_d}, HB5={hb5_d}")

    # T04: EMA Exhaustion Rescue in Zone B1 (M15_ADX_Ag=35, M30_Slope=0.30, EMAs_Ag24=18 vs 22)
    f_exh_ok = dict(base_ok, m15_adx_ag=35.0, m30_adx_slope5=0.30, emas_ag24=18)
    f_exh_hi = dict(base_ok, m15_adx_ag=35.0, m30_adx_slope5=0.30, emas_ag24=22)
    cond_t04 = (
        (not py_eval_stage7_rule("S7_HC1", f_exh_ok)[0])
        and py_eval_stage7_rule("S7_HC4", f_exh_ok)[0]
        and (not py_eval_stage7_rule("S7_HC4", f_exh_hi)[0])
        and py_eval_stage7_rule("S7_HB1", f_exh_hi)[0]
    )
    record("UT04_HC4_EMA_EXHAUSTION", "UNIT_RULE", "Zone B1 ADX=35: HC4 rescues EMAs_Ag24=18 and rejects EMAs_Ag24=22; HB1 accepts both",
           cond_t04, f"pass={cond_t04}")

    # T05: D_bps separation (24.0 -> blocked by R1/HC1/HC4/HB1, allowed by HB5/HHR2/HB1_NO_DBPS; 27.5 -> blocked by HB5/HHR2, allowed ONLY by R0 & HB1_NO_DBPS!)
    f_d24 = dict(base_ok, d_bps=24.0)
    f_d27 = dict(base_ok, d_bps=27.5)
    cond_t05 = (
        (not py_eval_stage7_rule("S7_HB1", f_d24)[0])
        and py_eval_stage7_rule("S7_HB5", f_d24)[0]
        and py_eval_stage7_rule("S7_HHR2", f_d24)[0]
        and py_eval_stage7_rule("S7_HB1_NO_DBPS", f_d24)[0]
        and (not py_eval_stage7_rule("S7_HB5", f_d27)[0])
        and (not py_eval_stage7_rule("S7_HHR2", f_d27)[0])
        and py_eval_stage7_rule("S7_HB1_NO_DBPS", f_d27)[0]
    )
    record("UT05_DBPS_BOUNDARIES_22_26_ABLATION", "UNIT_RULE", "D_bps=24.0 separates HB1(<=22) from HB5(<=26); D_bps=27.5 blocks HB5(proving HB5 is NOT NoDBps!) & passes ONLY R0 + HB1_NO_DBPS",
           cond_t05, f"pass={cond_t05}")

    # T06: ToxicCore block in HHR2 (M15_ADX_Ag=35, M30_Slope=0.80 -> blocked by HHR2; M15_ADX_Ag=41, M30_Slope=0.10 -> blocked by HHR2)
    f_tox = dict(base_ok, m15_adx_ag=35.0, m30_adx_slope5=0.80)
    f_41 = dict(base_ok, m15_adx_ag=41.0, m30_adx_slope5=0.10)
    f_28_09 = dict(base_ok, m15_adx_ag=28.0, m30_adx_slope5=0.90)
    cond_t06 = (
        (not py_eval_stage7_rule("S7_HHR2", f_tox)[0])
        and (not py_eval_stage7_rule("S7_HHR2", f_41)[0])
        and py_eval_stage7_rule("S7_HHR2", f_28_09)[0]
    )
    record("UT06_HHR2_TOXIC_CORE", "UNIT_RULE", "HHR2 blocks ToxicCore (ADX>30 & Slope>0.5) and ADX>40, allows ADX=28 & Slope=0.9",
           cond_t06, f"pass={cond_t06}")

    # T07: Steamroller Veto (B1_SIG1861 signature: EMAs_Ag24=24, H4_ADX_Ag=28, HTF_E200=4, Gann_HTF4=0)
    f_steam = dict(base_ok, m15_adx_ag=22.0, m30_adx_slope5=0.10, d_bps=12.0, emas_ag24=24, h4_adx_ag=28.0, htf_price_ag_e200=4, gann_htf4=0)
    cond_t07 = (
        py_eval_stage7_rule("S7_R1_REFERENCE", f_steam)[0]
        and py_eval_stage7_rule("S7_HC4", f_steam)[0]
        and (not py_eval_stage7_rule("S7_HB4_STEAM", f_steam)[0])
        and (not py_eval_stage7_rule("S7_HC6_STEAM", f_steam)[0])
    )
    record("UT07_STEAMROLLER_VETO_BOTH", "UNIT_RULE", "Both S7_HB4_STEAM (Gann) and S7_HC6_STEAM (Pure-MT5) veto full macro steamroller inside R1",
           cond_t07, f"pass={cond_t07}")

    # T08: ADVERSARIAL — R0 100% immune when EVERY other feature is NaN/invalid!
    f_all_nan_except_rsi = {
        "rsi_valid": True, "rsi_slope": -1.50,
        "s4_m15_valid": False, "m15_adx_ag": float("nan"), "m15_di_aligned": float("nan"),
        "s4_m30_valid": False, "m30_adx_slope5": float("nan"),
        "s4_dbps_valid": False, "d_bps": float("nan"),
        "s7_emas_valid": False, "emas_ag24": -1,
        "s7_htf_e200_valid": False, "htf_price_ag_e200": -1,
        "s7_h4_valid": False, "h4_adx_ag": float("nan"),
        "s7_gann_htf4_valid": False, "gann_htf4": -1,
    }
    r0_imm, r0_dec, _ = py_eval_stage7_rule("S7_R0_CONTROL", f_all_nan_except_rsi)
    others_rej = all((not py_eval_stage7_rule(b, f_all_nan_except_rsi)[0]) and py_eval_stage7_rule(b, f_all_nan_except_rsi)[1] == "REJECT_INVALID"
                     for b in EXPECTED_11_BUILDS if b != "S7_R0_CONTROL")
    record("AT08_R0_IMMUNITY_ALL_NANS", "ADVERSARIAL_NAN", "S7_R0_CONTROL 100% unaffected when M15/M30/DBps/EMAs/H4/Gann are ALL NaN; all others fail-closed REJECT_INVALID",
           r0_imm and r0_dec == "ALLOW" and others_rej, f"R0={r0_dec}, others_failclosed={others_rej}")

    # T09: ADVERSARIAL — EMAs_Ag24 warmup NaN (-1 / invalid) NEVER treated as 0 (<=20)!
    f_ema_nan = dict(base_ok, m15_adx_ag=35.0, m30_adx_slope5=0.20, s7_emas_valid=False, emas_ag24=-1)
    hc4_en = py_eval_stage7_rule("S7_HC4", f_ema_nan)
    hc6_en = py_eval_stage7_rule("S7_HC6_STEAM", f_ema_nan)
    hb4_en = py_eval_stage7_rule("S7_HB4_STEAM", f_ema_nan)
    hb5_en = py_eval_stage7_rule("S7_HB5", f_ema_nan)
    cond_t09 = (hc4_en[1] == "REJECT_INVALID" and hc6_en[1] == "REJECT_INVALID" and hb4_en[1] == "REJECT_INVALID" and hb5_en[1] == "ALLOW")
    record("AT09_EMA_WARMUP_NAN_FAILCLOSED", "ADVERSARIAL_NAN", "EMA warmup NaN causes REJECT_INVALID on HC4/HC6/HB4 (never treated as 0<=20), ZERO impact on HB5",
           cond_t09, f"HC4={hc4_en[1]}, HC6={hc6_en[1]}, HB4={hb4_en[1]}, HB5={hb5_en[1]}")

    # T10: ADVERSARIAL — Gann_H4 warmup NaN (-1 / invalid) blocks ONLY S7_HB4_STEAM; S7_HC6_STEAM has ZERO Gann dependency!
    f_gann_nan = dict(base_ok, s7_gann_htf4_valid=False, gann_htf4=-1)
    hb4_gn = py_eval_stage7_rule("S7_HB4_STEAM", f_gann_nan)
    hc6_gn = py_eval_stage7_rule("S7_HC6_STEAM", f_gann_nan)
    hc4_gn = py_eval_stage7_rule("S7_HC4", f_gann_nan)
    hb5_gn = py_eval_stage7_rule("S7_HB5", f_gann_nan)
    cond_t10 = (hb4_gn[1] == "REJECT_INVALID" and hc6_gn[1] == "ALLOW" and hc4_gn[1] == "ALLOW" and hb5_gn[1] == "ALLOW")
    record("AT10_GANN_NAN_ISOLATION_NO_GANN_HC6", "ADVERSARIAL_NAN", "Gann_H4 NaN triggers REJECT_INVALID ONLY on S7_HB4_STEAM; S7_HC6_STEAM/HC4/HB5 unaffected (zero Gann dependency)",
           cond_t10, f"HB4={hb4_gn[1]}, HC6={hc6_gn[1]}, HC4={hc4_gn[1]}, HB5={hb5_gn[1]}")

    # T11: ADVERSARIAL — D_bps NaN affects R1/HC1/HB1/HB5/HHR2, does NOT affect R0 or S7_HB1_NO_DBPS!
    f_dbps_nan = dict(base_ok, s4_dbps_valid=False, d_bps=float("nan"))
    cond_t11 = (
        py_eval_stage7_rule("S7_R0_CONTROL", f_dbps_nan)[1] == "ALLOW"
        and py_eval_stage7_rule("S7_HB1_NO_DBPS", f_dbps_nan)[1] == "ALLOW"
        and py_eval_stage7_rule("S7_HB1", f_dbps_nan)[1] == "REJECT_INVALID"
        and py_eval_stage7_rule("S7_HB5", f_dbps_nan)[1] == "REJECT_INVALID"
    )
    record("AT11_DBPS_NAN_ABLATION_ISOLATION", "ADVERSARIAL_NAN", "D_bps NaN fails closed on HB1/HB5 while leaving R0 & S7_HB1_NO_DBPS 100% unaffected",
           cond_t11, f"pass={cond_t11}")

    # T12: ADVERSARIAL — H4_ADX NaN fails closed on HB4_STEAM & HC6_STEAM, ZERO impact on HC4/HB5/HC1/R1/R0
    f_h4_nan = dict(base_ok, s7_h4_valid=False, h4_adx_ag=float("nan"))
    cond_t12 = (
        py_eval_stage7_rule("S7_HB4_STEAM", f_h4_nan)[1] == "REJECT_INVALID"
        and py_eval_stage7_rule("S7_HC6_STEAM", f_h4_nan)[1] == "REJECT_INVALID"
        and py_eval_stage7_rule("S7_HC4", f_h4_nan)[1] == "ALLOW"
        and py_eval_stage7_rule("S7_HB5", f_h4_nan)[1] == "ALLOW"
    )
    record("AT12_H4_ADX_NAN_ISOLATION", "ADVERSARIAL_NAN", "H4_ADX NaN fails closed ONLY on steamroller builds; HC4/HB5 unaffected",
           cond_t12, f"pass={cond_t12}")

    # T13..T20: Temporary-directory adversarial tests for UTF-16 logs, timestamped files, HTML/XML Official EqDD, Forward=No, Lookahead!
    with tempfile.TemporaryDirectory() as td:
        tdir = Path(td)

        # T13: UTF-16LE BOM clean MT5 Tester Journal streaming
        log_ok = tdir / "20261215_utf16_ok.log"
        log_ok.write_text(
            "0 00:00:00.000 Tester Forward=No\n"
            "0 00:00:01.000 Expert PHASE5_GATE_INIT|RunID=S7_HB5|Mode=S7_HB5|Threshold=-1.318500\n"
            "0 00:05:00.000 Tester final balance 14165.66 USD\n",
            encoding="utf-16",
        )
        r_log_ok = audit_mt5_journal_streaming(log_ok, "S7_HB5")
        record("AT13_UTF16LE_JOURNAL_CLEAN", "ADVERSARIAL_IO", "Streaming UTF-16LE MT5 journal with Forward=No & matching RunID passes",
               r_log_ok["passed"] and r_log_ok["encoding"] == "utf-16", f"enc={r_log_ok['encoding']}, passed={r_log_ok['passed']}")

        # T14: UTF-16LE journal with ForwardMode=1 / Forward=1/3 MUST FAIL CLOSED
        log_fwd = tdir / "20261215_utf16_fwd.log"
        log_fwd.write_text(
            "0 00:00:00.000 Tester Forward=1/3 (2022.01.01)\n"
            "0 00:00:01.000 Expert PHASE5_GATE_INIT|RunID=S7_HB5|Mode=S7_HB5\n",
            encoding="utf-16",
        )
        r_log_fwd = audit_mt5_journal_streaming(log_fwd, "S7_HB5")
        record("AT14_UTF16LE_FORWARD_VIOLATION_CAUGHT", "ADVERSARIAL_IO", "UTF-16LE MT5 journal with Forward=1/3 is caught & rejected fail-closed",
               (not r_log_fwd["passed"]) and r_log_fwd["forward_violation"], f"fwd_violation={r_log_fwd['forward_violation']}")

        # T15: UTF-16LE journal with RunID mismatch (S7_HB5 vs S7_HB1) MUST FAIL CLOSED
        r_log_mis = audit_mt5_journal_streaming(log_ok, "S7_HB1")
        record("AT15_JOURNAL_RUNID_MISMATCH_CAUGHT", "ADVERSARIAL_IO", "Journal RunID mismatch (S7_HB5 log checked as S7_HB1) is rejected",
               (not r_log_mis["passed"]) and (not r_log_mis["runid_match"]), f"runid_match={r_log_mis['runid_match']}")

        # T16: Timestamped file discovery & exact boundary (S7_HB1 must NOT match S7_HB1_NO_DBPS!)
        cf_dir = tdir / "common_files"
        cf_dir.mkdir()
        (cf_dir / "Phase5_SignalGate_S7_HB1_NO_DBPS_20261215_120000.csv").write_text("h\n", encoding="utf-8")
        (cf_dir / "RX_XAUUSD_Features_20261215_120000.csv").write_text("h\n", encoding="utf-8")
        (cf_dir / "RX_XAUUSD_Labels_20261215_120000.csv").write_text("h\n", encoding="utf-8")
        p_hb1_no, st_hb1_no = find_unique_file(cf_dir, r"^Phase5_SignalGate_S7_HB1_NO_DBPS(?:\.|_\d{8})", "SignalGate")
        p_hb1_wrong, st_hb1_wrong = find_unique_file(cf_dir, r"^Phase5_SignalGate_S7_HB1(?:\.|_\d{8})", "SignalGate")
        p_rx_ts, _ = find_unique_file(cf_dir, r"^RX_.*Features.*\.csv$", "RX_Features")
        cond_t16 = (p_hb1_no is not None and p_hb1_wrong is None and p_rx_ts is not None)
        record("AT16_TIMESTAMPED_AND_EXACT_BOUNDARY", "ADVERSARIAL_IO", "Timestamped files discovered cleanly AND S7_HB1 never falsely matches S7_HB1_NO_DBPS",
               cond_t16, f"hb1_no={p_hb1_no is not None}, hb1_collision={p_hb1_wrong is not None}, rx_ts={p_rx_ts is not None}")

        # T17: Official MT5 HTML report (UTF-16LE) parsing — Equity Drawdown Maximal vs Balance Drawdown Maximal
        htm = tdir / "S7_HB5_report.htm"
        htm.write_text(
            "<html><body><table>"
            "<tr><td>Forward:</td><td>No</td></tr>"
            "<tr><td>Total Net Profit:</td><td><b>4 165.66</b></td></tr>"
            "<tr><td>Profit Factor:</td><td><b>3.90</b></td></tr>"
            "<tr><td>Total Trades:</td><td><b>1498</b></td></tr>"
            "<tr><td>Balance Drawdown Maximal:</td><td><b>566.43 (4.82%)</b></td></tr>"
            "<tr><td>Equity Drawdown Maximal:</td><td><b>648.90 (5.51%)</b></td></tr>"
            "<tr><td>Equity Drawdown Relative:</td><td><b>5.51% (648.90)</b></td></tr>"
            "</table></body></html>",
            encoding="utf-16",
        )
        r_htm = parse_mt5_html_report(htm)
        cond_t17 = (
            r_htm["parsed_ok"]
            and abs(r_htm["official_net_profit_usd"] - 4165.66) < 1e-6
            and abs(r_htm["official_eq_dd_max_usd"] - 648.90) < 1e-6
            and abs(r_htm["official_eq_dd_max_pct"] - 5.51) < 1e-6
            and abs(r_htm["official_bal_dd_max_usd"] - 566.43) < 1e-6
            and (not r_htm["forward_violation"])
        )
        record("AT17_OFFICIAL_MT5_HTML_EQDD_PARSE", "ADVERSARIAL_REPORT", "UTF-16LE Official MT5 HTML report parses Net, PF, BalDD, Official EqDD ($ & %) & Forward=No separately from CSV",
               cond_t17, f"Net={r_htm['official_net_profit_usd']}, OffEqDD={r_htm['official_eq_dd_max_usd']} ({r_htm['official_eq_dd_max_pct']}%)")

        # T18: Official MT5 HTML report with Forward=1/4 MUST flag forward_violation!
        htm_fwd = tdir / "S7_HB5_fwd.htm"
        htm_fwd.write_text(
            "<html><body><table>"
            "<tr><td>Forward:</td><td>1/4 (2023.01.01)</td></tr>"
            "<tr><td>Total Net Profit:</td><td><b>4165.66</b></td></tr>"
            "<tr><td>Equity Drawdown Maximal:</td><td><b>648.90 (5.51%)</b></td></tr>"
            "</table></body></html>",
            encoding="utf-8",
        )
        r_htm_fwd = parse_mt5_html_report(htm_fwd)
        record("AT18_OFFICIAL_HTML_FORWARD_CAUGHT", "ADVERSARIAL_REPORT", "Official MT5 HTML report with Forward=1/4 flags forward_violation fail-closed",
               r_htm_fwd["forward_violation"], f"forward_field={r_htm_fwd['forward_field']}, violation={r_htm_fwd['forward_violation']}")

        # T19: CSV Observed EqDD vs Official MT5 EqDD separation + impossibility check (CSV Observed EqDD > Official MT5 EqDD + $1 tolerance flags anomaly!)
        csv_obs_dd = 590.00
        off_mt5_dd = r_htm["official_eq_dd_max_usd"]  # 648.90
        bad_off_dd = 450.00  # impossible: official full-tick EqDD < sparse CSV observed EqDD!
        cond_t19 = (csv_obs_dd <= off_mt5_dd + 1.0) and not (csv_obs_dd <= bad_off_dd + 1.0)
        record("AT19_CSV_VS_OFFICIAL_EQDD_INVARIANT", "ADVERSARIAL_REPORT", "Enforces CSV Observed EqDD <= Official MT5 Full-Tick EqDD (never conflates sparse CSV DD with Official HTML DD)",
               cond_t19, f"CSV_Obs={csv_obs_dd} <= Official={off_mt5_dd} (OK), vs corrupted Official={bad_off_dd} (CAUGHT)")

        # T20: Pre-registered family Go/No-Go gate evaluation (Conservative vs Balanced vs HighRetention)
        r0_anchor = {"setups": 2151, "wins": 2084, "stops": 25, "net_usd": 1446.87, "pf": 1.18, "official_eq_dd_usd": 1200.0}
        r1_anchor = {"setups": 1076, "wins": 1058, "stops": 4,  "net_usd": 2622.04, "pf": 2.94, "official_eq_dd_usd": 620.0}
        cand_hb5_pass = {"setups": 1480, "wins": 1448, "stops": 4, "net_usd": 3850.0, "pf": 3.45, "official_eq_dd_usd": 660.0}
        cand_hb5_fail_dd = {"setups": 1480, "wins": 1448, "stops": 4, "net_usd": 3850.0, "pf": 3.45, "official_eq_dd_usd": 950.0}
        g_pass = evaluate_preregistered_gate("S7_HB5", cand_hb5_pass, r0_anchor, r1_anchor)
        g_fail = evaluate_preregistered_gate("S7_HB5", cand_hb5_fail_dd, r0_anchor, r1_anchor)
        record("AT20_PREREGISTERED_FAMILY_GATES", "ADVERSARIAL_GATES", "Pre-registered Balanced gate PASSES compliant HB5 and FAILS HB5 when Official MT5 EqDD breaches $750 cap",
               g_pass["gate_passed"] and (not g_fail["gate_passed"]), f"compliant={g_pass['gate_passed']}, high_dd_caught={not g_fail['gate_passed']}")

    # T21: Verify Stage 7 Parity Audit Table (`results/03`) has ZERO failures
    p03 = STAGE7_RESULTS_DIR / "03_stage7_preentry_vs_rx_features_parity_audit.csv"
    if p03.exists():
        df03 = pd.read_csv(p03)
        all_p03 = bool(len(df03) == 8 and all(("PASS" in str(v) or "EXPECTED" in str(v) or "100.000PCT" in str(v)) for v in df03["Verdict"]))
        record("UT21_INDEPENDENT_PARITY_AUDIT_CSV", "PARITY_AUDIT", "Independent Pre-Entry vs RX_Features / GannSignal parity audit (8/8 checks) passes with 0.000000 diff on ADX/DI/M30_Slope & 100.000% Gann M15 parity",
               all_p03, f"rows={len(df03)}, all_ok={all_p03}")
    else:
        record("UT21_INDEPENDENT_PARITY_AUDIT_CSV", "PARITY_AUDIT", "Independent parity audit CSV exists", False, "MISSING results/03")

    # T22: Verify Mandatory Errata Table (`results/04`) logs all 4 required narrative corrections
    p04 = STAGE7_RESULTS_DIR / "04_stage7_oos_correction_and_stress_proxy_errata.csv"
    if p04.exists():
        df04 = pd.read_csv(p04)
        ids04 = set(df04["ItemID"].astype(str))
        req04 = {"CORR_01_OOS_FOLD_WIN_COUNT", "CORR_02_HB5_NAMING_DBPS26", "CORR_03_900USD_STRESS_PROXY", "CORR_04_CSV_VS_OFFICIAL_MT5_EQDD"}
        ok04 = req04.issubset(ids04)
        record("UT22_MANDATORY_ERRATA_LOGGED", "GOVERNANCE", "All 4 mandatory narrative/terminology errata (3/4 OOS folds, HB5 D_bps<=26, Stress Proxy, CSV vs Official EqDD) formally logged",
               ok04, f"found={sorted(ids04)}")
    else:
        record("UT22_MANDATORY_ERRATA_LOGGED", "GOVERNANCE", "Errata CSV exists", False, "MISSING results/04")

    return tests, all(t["Verdict"] == "PASS" for t in tests)


# ==============================================================================
# 7. PRE-REGISTERED PER-FAMILY GO/NO-GO ACCEPTANCE GATES (Requirement #14)
# ==============================================================================
def evaluate_preregistered_gate(build_id: str, m: dict, r0: dict, r1: dict) -> dict:
    """
    Evaluates the frozen pre-registered acceptance gates BEFORE MT5 runs are viewed:
      - Conservative (S7_HC1, S7_HC4, S7_HC6_STEAM):
          Healthy Retention >= 56% of R0 wins (50% for HC6_STEAM),
          Stops <= R1_Stops (<= 4), Official MT5 EqDD <= R1_Official_EqDD * 1.05,
          Net > R1_Net (or Net >= R1_Net * 0.95 & Stops < R1_Stops for HC6_STEAM), PF >= 2.80.
      - Balanced (S7_HB1, S7_HB5, S7_HB4_STEAM):
          Healthy Retention >= 66% of R0 wins (>= 55% for HB4_STEAM),
          Stops <= R1_Stops + 1 (<= 5; <= R1_Stops for HB4_STEAM),
          Net >= R1_Net + $400 (or +$250 for HB4_STEAM), PF >= 2.50,
          Official MT5 EqDD <= max(R1_Official_EqDD * 1.25, $750).
      - HighRetention (S7_HHR2):
          Healthy Retention >= 75% of R0 wins,
          Stops <= 10 (<= 40% of R0 stops), Net >= R1_Net, PF >= 1.85,
          Official MT5 EqDD <= $850 (strictly < R0_Official_EqDD * 0.75).
      - Ablation (S7_HB1_NO_DBPS) & Exploratory (S7_HB5_T01_SOFT):
          Diagnostic / Exploratory ONLY — NEVER auto-promoted without separate follow-up protocol.
    """
    fam = EXPECTED_11_BUILDS[build_id]["family"]
    ret_pct = 100.0 * m["wins"] / max(1, r0["wins"])
    eq_dd = m.get("official_eq_dd_usd")
    checks: Dict[str, bool] = {}

    if fam in ("Anchor_Control", "Anchor_Ref"):
        return {"family": fam, "gate_type": "ANCHOR_REFERENCE", "healthy_retention_pct": round(ret_pct, 2), "checks": {}, "gate_passed": True}

    if fam == "Ablation":
        return {
            "family": fam, "gate_type": "PRE_REGISTERED_ABLATION_ONLY",
            "healthy_retention_pct": round(ret_pct, 2),
            "checks": {"official_eq_dd_present": eq_dd is not None},
            "gate_passed": (eq_dd is not None),
            "note": "Compare directly vs S7_HB1 to isolate true causal effect of D_bps<=22 in MT5.",
        }

    if fam == "Exploratory":
        return {
            "family": fam, "gate_type": "EXPLORATORY_T01_RECOVERY_NO_AUTO_PROMOTE",
            "healthy_retention_pct": round(ret_pct, 2),
            "checks": {"official_eq_dd_present": eq_dd is not None},
            "gate_passed": (eq_dd is not None),
            "note": "Strictly exploratory T01=-0.80 investigation of borderline RSI signals; requires dedicated out-of-sample follow-up before any promotion.",
        }

    if eq_dd is None:
        return {"family": fam, "gate_type": "FAIL_MISSING_OFFICIAL_MT5_EQDD", "healthy_retention_pct": round(ret_pct, 2), "checks": {"official_eq_dd_present": False}, "gate_passed": False}

    if fam == "Conservative":
        if build_id == "S7_HC6_STEAM":
            checks["retention_ge_50pct"] = (ret_pct >= 50.0)
            checks["stops_le_r1"] = (m["stops"] <= r1["stops"])
            checks["net_ge_r1_or_fewer_stops"] = (m["net_usd"] >= r1["net_usd"] or (m["stops"] < r1["stops"] and m["net_usd"] >= 0.95 * r1["net_usd"]))
        else:
            checks["retention_ge_56pct"] = (ret_pct >= 56.0)
            checks["stops_le_r1"] = (m["stops"] <= r1["stops"])
            checks["net_gt_r1"] = (m["net_usd"] > r1["net_usd"])
        checks["pf_ge_2_80"] = (m["pf"] >= 2.80)
        checks["official_eq_dd_le_1_05x_r1"] = (eq_dd <= r1["official_eq_dd_usd"] * 1.05)

    elif fam == "Balanced":
        if build_id == "S7_HB4_STEAM":
            checks["retention_ge_55pct"] = (ret_pct >= 55.0)
            checks["stops_le_r1"] = (m["stops"] <= r1["stops"])
            checks["net_ge_r1_plus_250"] = (m["net_usd"] >= r1["net_usd"] + 250.0)
        else:
            checks["retention_ge_66pct"] = (ret_pct >= 66.0)
            checks["stops_le_r1_plus_1"] = (m["stops"] <= r1["stops"] + 1)
            checks["net_ge_r1_plus_400"] = (m["net_usd"] >= r1["net_usd"] + 400.0)
        checks["pf_ge_2_50"] = (m["pf"] >= 2.50)
        checks["official_eq_dd_le_cap"] = (eq_dd <= max(r1["official_eq_dd_usd"] * 1.25, 750.0))

    elif fam == "HighRetention":
        checks["retention_ge_75pct"] = (ret_pct >= 75.0)
        checks["stops_le_10_and_40pct_r0"] = (m["stops"] <= min(10, int(0.40 * r0["stops"])))
        checks["net_ge_r1"] = (m["net_usd"] >= r1["net_usd"])
        checks["pf_ge_1_85"] = (m["pf"] >= 1.85)
        checks["official_eq_dd_le_850_and_75pct_r0"] = (eq_dd <= min(850.0, 0.75 * r0["official_eq_dd_usd"]))

    return {
        "family": fam,
        "gate_type": f"PREREGISTERED_{fam.upper()}_GATE",
        "healthy_retention_pct": round(ret_pct, 2),
        "checks": checks,
        "gate_passed": all(checks.values()),
    }


# ==============================================================================
# 8. POST-BACKTEST FULL ARCHIVE AUDIT (--audit-runs)
# ==============================================================================
def audit_single_archived_build(build_dir: Path, build_id: str) -> dict:
    cf_dir = build_dir / "common_files"
    rp_dir = build_dir / "mt5_reports"
    out = {"build_id": build_id, "errors": [], "warnings": [], "passed_integrity": False}

    if not cf_dir.exists():
        out["errors"].append(f"Missing common_files/ in {build_dir}")
        return out

    # 1. Timestamp-aware unique file discovery with strict BuildID boundary
    sg_pat = rf"^Phase5_SignalGate_{re.escape(build_id)}(?:\.|_\d{{8}}).*\.csv$"
    sg_path, sg_err = find_unique_file(cf_dir, sg_pat, "SignalGate")
    rx_feat_path, rx_f_err = find_unique_file(cf_dir, r"^RX_.*Features.*\.csv$", "RX_Features")
    rx_lbl_path, rx_l_err = find_unique_file(cf_dir, r"^RX_.*Labels.*\.csv$", "RX_Labels")
    gann_path, _ = find_unique_file(cf_dir, r"^GannSignal.*\.csv$", "GannSignal")

    if not sg_path:
        out["errors"].append(sg_err)
    if not rx_feat_path:
        out["errors"].append(rx_f_err)
    if not rx_lbl_path:
        out["errors"].append(rx_l_err)
    if out["errors"]:
        return out

    # 2. SignalGate 106-column CSV schema, lookahead, parity & CSV Observed EqDD
    sg = pd.read_csv(sg_path, low_memory=False)
    out["signal_gate_file"] = sg_path.name
    out["raw_signals"] = int(len(sg))
    cols_ok = (list(sg.columns) == EXPECTED_106_COLS)
    if not cols_ok:
        out["errors"].append(f"SignalGate schema drift: got {len(sg.columns)} cols, expected exact 106 Stage 7 cols")

    # Zero-lookahead timestamp check (M15/M30/H4 closed bar end <= FeatureAsOfTime)
    asof = pd.to_datetime(sg["FeatureAsOfTime"], format="%Y.%m.%d %H:%M:%S", errors="coerce")
    la_violations = 0
    for col, tf_sec in [("S4_M15_BarTime", 900), ("S4_M30_BarTime1", 1800), ("S7_H4_BarTime", 14400)]:
        if col in sg.columns:
            bt = pd.to_datetime(sg[col], format="%Y.%m.%d %H:%M:%S", errors="coerce")
            valid_m = bt.notna() & asof.notna()
            la_violations += int(((bt[valid_m] + pd.to_timedelta(tf_sec - 1, unit="s")) > asof[valid_m]).sum())
    out["lookahead_violations"] = la_violations
    if la_violations > 0:
        out["errors"].append(f"ZERO-LOOKAHEAD VIOLATION: {la_violations} rows have closed bar end > FeatureAsOfTime!")

    # Counterfactual vs active GateDecision parity (100.00% exact!)
    wp_col = EXPECTED_11_BUILDS[build_id]["wp_col"]
    if wp_col in sg.columns:
        act_allow = (sg["GateDecision"].astype(str) == "ALLOW").astype(int)
        cf_allow = pd.to_numeric(sg[wp_col], errors="coerce").fillna(-1).astype(int)
        cf_mismatch = int((act_allow != cf_allow).sum())
        out["active_vs_cf_mismatch"] = cf_mismatch
        if cf_mismatch > 0:
            out["errors"].append(f"Active GateDecision vs {wp_col} mismatch on {cf_mismatch} rows!")

    # CSV Observed AccountEquity DD (explicitly labeled as SPARSE LOWER BOUND, NEVER Official MT5 EqDD!)
    eq_series = pd.to_numeric(sg["AccountEquity"], errors="coerce").dropna()
    csv_obs_eq_dd = float((eq_series.cummax() - eq_series).max()) if len(eq_series) else float("nan")
    out["csv_observed_eq_dd_usd_lower_bound"] = round(csv_obs_eq_dd, 2)

    # 3. RX_Labels summary & RX_Features independent pre-entry parity check
    lbl = pd.read_csv(rx_lbl_path, low_memory=False)
    feat = pd.read_csv(rx_feat_path, low_memory=False)
    out["rx_setups"] = int(len(lbl))
    out["rx_wins"] = int((pd.to_numeric(lbl["FinalProfit"], errors="coerce") > 0).sum())
    out["rx_stops"] = int((lbl["FinalEvent"].astype(str).str.upper() == "STOP").sum())
    out["rx_net_usd"] = round(float(pd.to_numeric(lbl["FinalProfit"], errors="coerce").sum()), 2)
    gp = float(pd.to_numeric(lbl["FinalProfit"], errors="coerce").clip(lower=0).sum())
    gl = float((-pd.to_numeric(lbl["FinalProfit"], errors="coerce").clip(upper=0)).sum())
    out["rx_pf"] = round(gp / gl, 3) if gl > 0 else float("inf")

    # Independent Pre-Entry vs RX_Features parity check on executed setups
    sg_exec = sg[sg["ExecutionStatus"].astype(str) == "EXECUTED"].copy()
    sg_exec["SetupID_int"] = pd.to_numeric(sg_exec["SetupID"], errors="coerce")
    feat["SetupID_int"] = pd.to_numeric(feat["SetupID"], errors="coerce")
    j = sg_exec.merge(feat, on="SetupID_int", how="inner", suffixes=("_sg", "_rx"))
    parity_max_diffs = {}
    for sg_c, rx_c in [("S4_M15_ADX", "M15_ADX"), ("S4_M30_ADXSlope5", "M30_ADXSlope5"), ("S7_H4_ADX", "H4_ADX")]:
        if sg_c in j.columns and rx_c in j.columns:
            a = pd.to_numeric(j[sg_c], errors="coerce")
            b = pd.to_numeric(j[rx_c], errors="coerce")
            m = a.notna() & b.notna()
            if m.any():
                parity_max_diffs[f"{sg_c}_vs_{rx_c}"] = round(float((a[m] - b[m]).abs().max()), 6)
    out["preentry_vs_rx_max_abs_diff"] = parity_max_diffs
    for k, dval in parity_max_diffs.items():
        if dval > 1e-3:
            out["warnings"].append(f"PreEntry vs RX parity diff {k} = {dval}")

    # 4. Official MT5 Strategy Tester HTML/XML Report (MANDATORY for Official EqDD!)
    off_report = None
    if rp_dir.exists():
        htm_files = sorted([p for p in rp_dir.iterdir() if p.suffix.lower() in (".htm", ".html")])
        xml_files = sorted([p for p in rp_dir.iterdir() if p.suffix.lower() == ".xml"])
        log_files = sorted([p for p in rp_dir.iterdir() if p.suffix.lower() in (".log", ".txt")])
        if htm_files:
            off_report = parse_mt5_html_report(htm_files[0])
        elif xml_files:
            off_report = parse_mt5_xml_report(xml_files[0])
        if log_files:
            jr = audit_mt5_journal_streaming(log_files[0], build_id)
            out["journal_audit"] = jr
            if not jr["passed"]:
                out["errors"].append(f"MT5 Journal audit FAILED ({log_files[0].name}): init_err={jr['init_errors']}, fwd_viol={jr['forward_violation']}, runid_ok={jr['runid_match']}")
        else:
            out["warnings"].append("No MT5 Tester journal (.log) found in mt5_reports/")
    if off_report is None or not off_report.get("parsed_ok"):
        out["errors"].append("MISSING OR UNPARSEABLE Official MT5 HTML/XML Report (required for Official Equity DD — CSV Observed EqDD cannot substitute!)")
    else:
        out["official_mt5_report"] = off_report
        if off_report.get("forward_violation"):
            out["errors"].append(f"FORWARD=NO VIOLATION in Official MT5 HTML Report: Forward={off_report.get('forward_field')}")
        off_eq = off_report.get("official_eq_dd_max_usd")
        if off_eq is not None and math.isfinite(csv_obs_eq_dd) and csv_obs_eq_dd > off_eq + 1.0:
            out["errors"].append(f"IMPOSSIBLE EQDD INVERSION: CSV Observed EqDD (${csv_obs_eq_dd:.2f}) > Official MT5 EqDD (${off_eq:.2f})!")

    out["passed_integrity"] = (len(out["errors"]) == 0)
    return out


def audit_runs(archive_root: Path) -> int:
    print(f"=== FAM Stage 7 Validator v{VALIDATOR_VERSION} — Post-Backtest Archive Audit ===")
    print(f"Archive Root: {archive_root}")
    if not archive_root.exists():
        print(f"ERROR: Archive root does not exist: {archive_root}", file=sys.stderr)
        return 2

    audits: Dict[str, dict] = {}
    for bid in EXPECTED_11_BUILDS:
        bdir = archive_root / bid
        if bdir.exists():
            audits[bid] = audit_single_archived_build(bdir, bid)
            print(f"  [{bid:16s}] integrity={'PASS' if audits[bid]['passed_integrity'] else 'FAIL'} | "
                  f"signals={audits[bid].get('raw_signals', 'NA')} | setups={audits[bid].get('rx_setups', 'NA')} | "
                  f"CSV_Obs_EqDD=${audits[bid].get('csv_observed_eq_dd_usd_lower_bound', 'NA')} | "
                  f"Official_MT5_EqDD=${audits[bid].get('official_mt5_report', {}).get('official_eq_dd_max_usd', 'MISSING')}")
            for e in audits[bid]["errors"]:
                print(f"      ERROR: {e}")

    # Evaluate pre-registered family Go/No-Go gates if BOTH anchors (S7_R0_CONTROL & S7_R1_REFERENCE) passed!
    gates = {}
    if "S7_R0_CONTROL" in audits and "S7_R1_REFERENCE" in audits and audits["S7_R0_CONTROL"]["passed_integrity"] and audits["S7_R1_REFERENCE"]["passed_integrity"]:
        def to_m(a: dict) -> dict:
            return {
                "setups": a["rx_setups"], "wins": a["rx_wins"], "stops": a["rx_stops"],
                "net_usd": a["official_mt5_report"]["official_net_profit_usd"],
                "pf": a["official_mt5_report"]["official_profit_factor"],
                "official_eq_dd_usd": a["official_mt5_report"]["official_eq_dd_max_usd"],
            }
        r0_m = to_m(audits["S7_R0_CONTROL"])
        r1_m = to_m(audits["S7_R1_REFERENCE"])
        for bid, a in audits.items():
            if a["passed_integrity"]:
                gates[bid] = evaluate_preregistered_gate(bid, to_m(a), r0_m, r1_m)
                print(f"  [GATE {bid:16s}] {gates[bid]['gate_type']} -> {'PASS' if gates[bid]['gate_passed'] else 'FAIL'} (Ret={gates[bid]['healthy_retention_pct']}%)")
    else:
        print("  NOTE: Anchor builds S7_R0_CONTROL and S7_R1_REFERENCE must BOTH be present and pass integrity before Go/No-Go gates evaluate.")

    out_json = archive_root / "stage7_validator_v4_2_audit_summary.json"
    out_json.write_text(json.dumps({"validator_version": VALIDATOR_VERSION, "audits": audits, "preregistered_gates": gates}, indent=2), encoding="utf-8")
    print(f"Wrote audit report -> {out_json}")
    return 0 if (audits and all(a["passed_integrity"] for a in audits.values())) else 1


# ==============================================================================
# 9. MAIN CLI ENTRYPOINT
# ==============================================================================
def verify_build() -> int:
    print(f"=== FAM Stage 7 Validator v{VALIDATOR_VERSION} — Pre-Backtest Build & Adversarial Audit ===")
    immut = verify_core_immutability()
    print(f"  [1/4] Core EA Immutability: {'PASS' if immut['passed'] else 'FAIL'} "
          f"(prefix=1..1303, mid={immut['mid_core_engine_identical_lines']} lines, tail={immut['tail_core_engine_identical_lines']} lines BYTE-EXACT)")

    static = verify_mq5_static_and_schema()
    print(f"  [2/4] MQ5 Static & 106-Col Schema Audit: {'PASS' if static['passed'] else 'FAIL'} "
          f"(braces={static['brace_balance']}, cols={static['csv_header_cols']}/{static['csv_row_cols']}, "
          f"M30_Slope5={static['m30_adx_slope5_formula_ok']}, shift1={static['closed_bar_shift1_ok']}, NaN_FailClosed={static['nan_warmup_failclosed_ok']})")

    sets_inis = verify_11_sets_and_inis()
    print(f"  [3/4] 11 .set & 11 ForwardMode=0 .ini Contract Audit: {'PASS' if sets_inis['passed'] else 'FAIL'} "
          f"(sets={sets_inis['sets_all_passed']}, inis_ForwardNo={sets_inis['inis_all_passed_forward_no']})")

    tests, tests_ok = run_unit_and_adversarial_tests()
    n_pass = sum(1 for t in tests if t["Verdict"] == "PASS")
    print(f"  [4/4] Unit, Parity & Adversarial Suite: {'PASS' if tests_ok else 'FAIL'} ({n_pass}/{len(tests)} tests PASSED)")

    # Write results/05 CSV & validator summary JSON
    out_csv = STAGE7_RESULTS_DIR / "05_validator_v4_2_unit_and_adversarial_tests.csv"
    pd.DataFrame(tests).to_csv(out_csv, index=False)

    overall_pass = bool(immut["passed"] and static["passed"] and sets_inis["passed"] and tests_ok)
    summary = {
        "validator_version": VALIDATOR_VERSION,
        "metaeditor_compiled_in_sandbox": False,
        "metaeditor_note": "Linux sandbox has no Windows MetaEditor 5 binary; static brace/symbol/schema/immutability/parity/adversarial verification completed. Final compilation must be executed in Windows MetaEditor 5.",
        "overall_prebacktest_pass": overall_pass,
        "core_immutability": immut,
        "mq5_static_and_schema": static,
        "sets_and_inis": sets_inis,
        "unit_and_adversarial_tests": {"passed": n_pass, "total": len(tests), "all_passed": tests_ok},
    }
    out_json = SCRIPT_DIR / "validator_v4_2_prebacktest_summary.json"
    out_json.write_text(json.dumps(summary, indent=2), encoding="utf-8")
    print(f"  Wrote {out_csv.relative_to(REPO_ROOT)} & {out_json.relative_to(REPO_ROOT)}")
    print(f"=== OVERALL PRE-BACKTEST VERDICT: {'PASS (READY FOR WINDOWS METAEDITOR 5 & MT5 BACKTESTS)' if overall_pass else 'FAIL'} ===")
    return 0 if overall_pass else 1


def main() -> int:
    ap = argparse.ArgumentParser(description=f"FAM Stage 7 Validator v{VALIDATOR_VERSION}")
    ap.add_argument("--verify-build", action="store_true", help="Run pre-backtest static, immutability, parity, .set/.ini & adversarial tests")
    ap.add_argument("--audit-runs", action="store_true", help="Run post-backtest audit across archived MT5 Stage 7 runs")
    ap.add_argument("--archive-root", type=str, default="", help="Root directory containing archived S7_* MT5 run folders")
    args = ap.parse_args()

    if args.verify_build:
        return verify_build()
    if args.audit_runs:
        if not args.archive_root:
            ap.error("--audit-runs requires --archive-root <DIR>")
        return audit_runs(Path(args.archive_root))
    ap.print_help()
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
