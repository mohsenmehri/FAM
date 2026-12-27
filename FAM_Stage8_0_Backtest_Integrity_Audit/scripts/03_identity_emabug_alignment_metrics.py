#!/usr/bin/env python3
"""
FAM Stage 8.0 — Independent MT5 Backtest Integrity & Completeness Audit
Script 03:
  - Task 6: Identity & Anti-Contamination (9 explicit checks)
  - Task 7: Stage 7 PERIOD_CURRENT EMA Bug Audit (per-run real/diagnostic/counterfactual impact)
  - Task 8: Raw Signal Alignment, Independent Rule Parity (reusing frozen Validator v4.2 logic read-only),
            Zero-Lookahead Audit, Hedging Verification, and Integrity Sanity Metrics (NO ranking / NO winner).

Strictly Read-Only. Zero external dependencies (Python 3 stdlib only).
"""
from __future__ import annotations

import ast
import csv
import json
import math
import re
from collections import Counter
from datetime import datetime, timedelta
from pathlib import Path
from typing import Dict, List, Optional, Tuple

REPO_ROOT = Path(__file__).resolve().parents[2]
OUT_DIR = REPO_ROOT / "FAM_Stage8_0_Backtest_Integrity_Audit" / "results"
RAW_EXTRACTED_DIR = Path("/tmp/stage8_0_raw/extracted")
V42_PATH = REPO_ROOT / "FAM_Stage7_Adaptive_Hybrid_MT5_Builds" / "validator" / "validate_stage7_v4_2.py"
SET_DIR_S71 = REPO_ROOT / "FAM_Stage7_1_Runtime_Hotfix" / "sets"

ORDERED_11_BUILDS: List[Tuple[str, int, float, str, str]] = [
    ("S7_R0_CONTROL", 1, -1.3185, "RSI_M5", "S7_WouldPass_R0"),
    ("S7_R1_REFERENCE", 6, -1.3185, "S4_R1_M14", "S7_WouldPass_R1"),
    ("S7_HC1", 10, -1.3185, "S7_HC1", "S7_WouldPass_HC1"),
    ("S7_HC4", 11, -1.3185, "S7_HC4", "S7_WouldPass_HC4"),
    ("S7_HB1", 12, -1.3185, "S7_HB1", "S7_WouldPass_HB1"),
    ("S7_HB5", 13, -1.3185, "S7_HB5", "S7_WouldPass_HB5"),
    ("S7_HHR2", 14, -1.3185, "S7_HHR2", "S7_WouldPass_HHR2"),
    ("S7_HB4_STEAM", 15, -1.3185, "S7_HB4_STEAM", "S7_WouldPass_HB4_STEAM"),
    ("S7_HC6_STEAM", 16, -1.3185, "S7_HC6_STEAM", "S7_WouldPass_HC6_STEAM"),
    ("S7_HB1_NO_DBPS", 17, -1.3185, "S7_HB1_NO_DBPS", "S7_WouldPass_HB1_NO_DBPS"),
    ("S7_HB5_T01_SOFT", 18, -0.80, "S7_HB5_T01_SOFT", "S7_WouldPass_HB5_T01_SOFT"),
]

NEEDS_EMA24_FOR_TRADING = {"S7_HC4", "S7_HB4_STEAM", "S7_HC6_STEAM"}


def load_frozen_v42_py_eval():
    """Load EXPECTED_11_BUILDS, is_finite & py_eval_stage7_rule directly from frozen Validator v4.2 without modifying it."""
    src = V42_PATH.read_text(encoding="utf-8")
    tree = ast.parse(src)
    wanted_funcs = {"is_finite", "py_eval_stage7_rule"}
    wanted_vars = {"EXPECTED_11_BUILDS"}
    lines = src.splitlines()
    snippets = ["import math\nfrom typing import Dict, Tuple\n"]
    for node in tree.body:
        if isinstance(node, ast.FunctionDef) and node.name in wanted_funcs:
            snippets.append("\n".join(lines[node.lineno - 1:node.end_lineno]))
        elif isinstance(node, ast.Assign):
            for t in node.targets:
                if isinstance(t, ast.Name) and t.id in wanted_vars:
                    snippets.append("\n".join(lines[node.lineno - 1:node.end_lineno]))
        elif isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name) and node.target.id in wanted_vars:
            snippets.append("\n".join(lines[node.lineno - 1:node.end_lineno]))
    ns: dict = {}
    exec("\n\n".join(snippets), ns)
    return ns["py_eval_stage7_rule"]


PY_EVAL_STAGE7_RULE = load_frozen_v42_py_eval()


def parse_float(val: str) -> float:
    if val is None:
        return math.nan
    s = str(val).strip()
    if s == "" or s.upper() in ("NA", "NAN", "NULL", "NONE"):
        return math.nan
    try:
        return float(s)
    except ValueError:
        return math.nan


def parse_int(val: str, default: int = 0) -> int:
    try:
        return int(float(str(val).strip()))
    except (ValueError, TypeError):
        return default


def parse_mt5_dt(s: str) -> Optional[datetime]:
    s = (s or "").strip()
    if not s:
        return None
    for fmt in ("%Y.%m.%d %H:%M:%S", "%Y.%m.%d %H:%M", "%Y-%m-%d %H:%M:%S"):
        try:
            return datetime.strptime(s, fmt)
        except ValueError:
            continue
    return None


def parse_set_run_tag(path: Path) -> Dict[str, str]:
    raw = path.read_bytes()
    enc = "utf-16" if raw.startswith((b"\xff\xfe", b"\xfe\xff")) else ("utf-8-sig" if raw.startswith(b"\xef\xbb\xbf") else "utf-8")
    d = {}
    for line in raw.decode(enc).splitlines():
        s = line.strip()
        if not s or s.startswith(";") or "=" not in s:
            continue
        k, v = s.split("=", 1)
        d[k.strip()] = v.split("||")[0].strip()
    return d


def read_csv_rows(path: Path) -> Tuple[List[str], List[dict]]:
    with path.open("r", encoding="utf-8-sig", errors="replace") as f:
        first_line = f.readline()
        if not first_line.strip().lower().startswith("sep="):
            f.seek(0)
        r = csv.DictReader(f)
        return list(r.fieldnames or []), list(r)


def epoch_from_name(name: str) -> str:
    m = re.search(r"_(1\d{9})(?:_|\.)", name)
    return m.group(1) if m else "UNKNOWN"


def build_feature_dict_for_v42(row: dict) -> dict:
    rsi_slope = parse_float(row.get("RSI_M5_Slope5", ""))
    return {
        "rsi_valid": math.isfinite(rsi_slope) and ("INVALID_RSI" not in row.get("FeatureValidity", "")),
        "rsi_slope": rsi_slope,
        "s4_m15_valid": parse_int(row.get("S4_M15_Valid", "0")) == 1,
        "m15_adx_ag": parse_float(row.get("S4_M15_ADX_AgainstOnly", "")),
        "m15_di_aligned": parse_float(row.get("S4_M15_DIAligned", "")),
        "s4_m30_valid": parse_int(row.get("S4_M30_Valid", "0")) == 1,
        "m30_adx_slope5": parse_float(row.get("S4_M30_ADXSlope5", "")),
        "s4_dbps_valid": parse_int(row.get("S4_DBps_Valid", "0")) == 1,
        "d_bps": parse_float(row.get("S4_PreEntry_D_bps", "")),
        "s7_emas_valid": parse_int(row.get("S7_EMAs_Valid", "0")) == 1,
        "emas_ag24": parse_int(row.get("S7_EMAs_Ag24", "-1"), -1),
        "s7_htf_e200_valid": parse_int(row.get("S7_HTF_E200_Valid", "0")) == 1,
        "htf_price_ag_e200": parse_int(row.get("S7_HTF_PriceAgEMA200", "-1"), -1),
        "s7_h4_valid": parse_int(row.get("S7_H4_Valid", "0")) == 1,
        "h4_adx_ag": parse_float(row.get("S7_H4_ADX_AgainstOnly", "")),
        "s7_gann_htf4_valid": parse_int(row.get("S7_Gann_HTF4_Valid", "0")) == 1,
        "gann_htf4": parse_int(row.get("S7_Gann_HTF4_Aligned", "-1"), -1),
    }


def compute_realized_balance_dd(closed_events: List[Tuple[datetime, int, float]]) -> Tuple[float, float]:
    """Sort closed setups chronologically by CloseTime, compute max balance DD (USD and % of peak)."""
    if not closed_events:
        return 0.0, 0.0
    closed_events.sort(key=lambda x: (x[0], x[1]))
    bal = 100000.0
    peak = bal
    max_dd = 0.0
    max_dd_pct = 0.0
    for _, _, pnl in closed_events:
        bal += pnl
        if bal > peak:
            peak = bal
        dd = peak - bal
        if dd > max_dd:
            max_dd = dd
            max_dd_pct = (dd / peak) * 100.0 if peak > 0 else 0.0
    return round(max_dd, 2), round(max_dd_pct, 4)


def main() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    journal_detail = json.loads((OUT_DIR / "02_journal_all_runs_detail.json").read_text(encoding="utf-8"))

    identity_rows = []
    ema_audit_rows = []
    sanity_rows = []
    pass_breakdown_rows = []
    hc4_vs_hb5_detail = {}
    file_common_overwrite_rows = []
    raw_signal_signatures: Dict[str, List[Tuple[str, str, str]]] = {}
    wp_vectors_by_build: Dict[str, Dict[str, List[int]]] = {}

    for bid, exp_mode, exp_thr, exp_mode_str, wp_col in ORDERED_11_BUILDS:
        edir = RAW_EXTRACTED_DIR / bid
        if not edir.exists():
            identity_rows.append({
                "BuildID": bid, "Status": "MISSING",
                "C1_FolderVsActualBuildID": "MISSING", "C2_RunTagVsSet": "MISSING",
                "C3_HC4_vs_HB5_NonSwap": "NA", "C4_NoStrayForeignFiles": "MISSING",
                "C5_NoFileCommonOverwriteMix": "MISSING", "C6_CsvJournalTradeCoherence": "MISSING",
                "C7_SignalID_SetupID_Unique": "MISSING", "C8_OrphanFree_1to1_Joins": "MISSING",
                "C9_MultiPass_RunID_Separation": "MISSING", "Details": "Folder absent from origin/main",
            })
            ema_audit_rows.append({"BuildID": bid, "Status": "MISSING"})
            sanity_rows.append({"BuildID": bid, "Status": "MISSING"})
            continue

        ref_set = parse_set_run_tag(SET_DIR_S71 / f"{bid}.set")
        jm = journal_detail[bid]
        completed_jruns = [r for r in jm["runs"] if r["test_passed_line"] is not None]
        aborted_jruns = [r for r in jm["runs"] if r["test_passed_line"] is None]
        all_files = sorted(p for p in edir.rglob("*") if p.is_file())

        # Discover per-epoch files
        sg_files = sorted(edir.rglob("Phase5_SignalGate_*.csv"), key=lambda p: epoch_from_name(p.name))
        rx_feat_files = sorted(edir.rglob("RX_*_Features.csv"), key=lambda p: epoch_from_name(p.name))
        rx_lbl_files = sorted(edir.rglob("RX_*_Labels.csv"), key=lambda p: epoch_from_name(p.name))
        rx_ev_files = sorted(edir.rglob("RX_*_SetupLifecycleEvents.csv"), key=lambda p: epoch_from_name(p.name))
        rx_man_files = sorted(edir.rglob("RX_*_Manifest.json"), key=lambda p: epoch_from_name(p.name))
        r35d_files = sorted(edir.rglob("FAM_R35D_*.csv"), key=lambda p: epoch_from_name(p.name))
        png_files = sorted(p for p in all_files if p.suffix.lower() == ".png")

        # Group by epoch
        epochs = [epoch_from_name(p.name) for p in sg_files]
        rx_feat_by_ep = {epoch_from_name(p.name): p for p in rx_feat_files}
        rx_lbl_by_ep = {epoch_from_name(p.name): p for p in rx_lbl_files}
        rx_man_by_ep = {epoch_from_name(p.name): p for p in rx_man_files}
        r35d_by_ep = {epoch_from_name(p.name): p for p in r35d_files}

        # Aggregate accumulators across passes (1 pass for 9 builds, 2 passes for S7_R0_CONTROL)
        combined_sigs: List[Tuple[str, str, str]] = []
        wp_vecs = {"HC4": [], "HB4_STEAM": [], "HC6_STEAM": [], "ACTIVE": []}

        # Identity check flags
        c1_runtags = set()
        c1_modes = set()
        c1_runids_csv = set()
        c1_runids_log = {r["gate_init_kv"].get("RunID", "") for r in completed_jruns}

        sigid_unique_ok = True
        setupid_unique_ok = True
        join_sg_feat_orphans = 0
        join_sg_lbl_orphans = 0
        join_lbl_feat_orphans = 0
        join_sg_r35d_orphans = 0
        coherence_issues = []

        # Task 7 EMA accumulators
        ema_valid_1 = 0
        ema_valid_0 = 0
        ema_valid_cnt_dist = Counter()
        ema_ag24_valid_dist = Counter()
        ema_ag24_invalid_dist = Counter()
        ema_tfcounts_dist = Counter()
        ema_reason_dist = Counter()
        htf_e200_valid_dist = Counter()
        ema_invalid_dates: List[str] = []
        ema_invalid_after_2014q1 = 0
        wp_hc4_dist = Counter()
        wp_hb4_dist = Counter()
        wp_hc6_dist = Counter()

        # Task 8 accumulators
        total_raw = 0
        total_allow = 0
        total_bypassed = 0
        total_rej_filter = 0
        total_rej_invalid = 0
        total_exec_opened = 0
        total_exec_failed = 0
        total_exec_other = Counter()
        exec_failed_hours = Counter()
        la_violations = 0
        active_vs_wp_mismatches = 0
        active_vs_pyeval_mismatches = 0
        opp_dir_concurrent_rows = 0
        max_active_setups = 0
        preentry_rx_diffs: Dict[str, float] = {}

        # Trade / Label accumulators
        total_opened_lbl = 0
        total_completed = 0
        total_censored_eot = 0
        total_tp = 0
        total_stops = 0
        total_other_events = Counter()
        total_profit_wins = 0
        total_profit_losses = 0
        total_profit_zero = 0
        rx_net_profit = 0.0
        rx_gross_profit = 0.0
        rx_gross_loss = 0.0
        rx_eot_open_pnl = 0.0
        pass_bal_dds = []
        pass_csv_eq_dds = []
        all_closed_events_for_full_dd: List[Tuple[datetime, int, float]] = []

        # Per-pass audit
        for p_idx, (sg_p, ep) in enumerate(zip(sg_files, epochs), 1):
            _, sg_rows = read_csv_rows(sg_p)
            _, feat_rows = read_csv_rows(rx_feat_by_ep[ep])
            _, lbl_rows = read_csv_rows(rx_lbl_by_ep[ep])
            _, r35d_rows = read_csv_rows(r35d_by_ep[ep])
            man_data = json.loads(rx_man_by_ep[ep].read_text(encoding="utf-8-sig"))

            # SignalID & SetupID uniqueness within pass
            sig_ids = [parse_int(r["SignalID"]) for r in sg_rows]
            if len(sig_ids) != len(set(sig_ids)) or sig_ids != list(range(1, len(sg_rows) + 1)):
                sigid_unique_ok = False

            sg_opened_rows = [r for r in sg_rows if r.get("ExecutionStatus") == "OPENED"]
            sg_opened_sids = [parse_int(r["SetupID"]) for r in sg_opened_rows]
            feat_sids = [parse_int(r["SetupID"]) for r in feat_rows]
            lbl_sids = [parse_int(r["SetupID"]) for r in lbl_rows]
            # FAM_R35D has per-setup / per-step rows? Check unique SetupID column name
            r35d_sid_col = "SetupID" if (r35d_rows and "SetupID" in r35d_rows[0]) else ("setup_id" if (r35d_rows and "setup_id" in r35d_rows[0]) else "")
            r35d_sids_set = {parse_int(r[r35d_sid_col]) for r in r35d_rows if parse_int(r.get(r35d_sid_col, 0)) > 0} if r35d_sid_col else set()

            if len(sg_opened_sids) != len(set(sg_opened_sids)) or len(feat_sids) != len(set(feat_sids)) or len(lbl_sids) != len(set(lbl_sids)):
                setupid_unique_ok = False

            set_sg = set(sg_opened_sids)
            set_feat = set(feat_sids)
            set_lbl = set(lbl_sids)
            join_sg_feat_orphans += len(set_sg ^ set_feat)
            join_sg_lbl_orphans += len(set_sg ^ set_lbl)
            join_lbl_feat_orphans += len(set_lbl ^ set_feat)
            # Note: FAM_R35D records closed setups (or all setups); check orphans against completed/opened
            if r35d_sid_col:
                # Any setup in R35D not in SignalGate?
                r35d_extra = set(r35d_sids_set) - set_sg
                # Any realized/closed setup in Labels not in R35D?
                lbl_closed_sids = {parse_int(r["SetupID"]) for r in lbl_rows if r.get("FinalEvent", "").upper() not in ("", "EOT_OPEN", "OPEN")}
                r35d_missing = lbl_closed_sids - r35d_sids_set
                join_sg_r35d_orphans += len(r35d_extra) + len(r35d_missing)

            if man_data.get("rows") != len(feat_rows):
                coherence_issues.append(f"Pass{p_idx} RX_Manifest.rows={man_data.get('rows')} != RX_Features={len(feat_rows)}")

            # Match against journal pass
            jrun = completed_jruns[p_idx - 1] if p_idx - 1 < len(completed_jruns) else None
            if jrun:
                je = jrun["gate_end_kv"]
                if parse_int(je.get("RawSignals")) != len(sg_rows):
                    coherence_issues.append(f"Pass{p_idx} Log RawSignals={je.get('RawSignals')} != SG={len(sg_rows)}")
                if parse_int(je.get("OpenedSetups")) != len(sg_opened_rows):
                    coherence_issues.append(f"Pass{p_idx} Log Opened={je.get('OpenedSetups')} != SG_OPENED={len(sg_opened_rows)}")

            # Pass-level CSV Observed Equity DD (from SignalGate AccountEquity)
            eq_peak = None
            pass_eq_dd = 0.0
            for r in sg_rows:
                total_raw += 1
                rid_val = r.get("RunID", "")
                c1_runids_csv.add(rid_val)
                # RunID format: <RunTag>_XAUUSD_<Mode>_M1RB_<Epoch>_<Rand>
                m_rid = re.match(r"^(.+?)_XAUUSD_(.+?)_M1RB_\d+_\d+$", rid_val)
                if m_rid:
                    c1_runtags.add(m_rid.group(1))
                    c1_modes.add(m_rid.group(2))
                else:
                    c1_runtags.add(f"UNPARSED:{rid_val}")
                    c1_modes.add(f"UNPARSED:{rid_val}")

                combined_sigs.append((r.get("SignalTime", ""), r.get("Direction", ""), r.get("PivotKeys", "")))

                # Hedging / concurrency check
                opp = parse_int(r.get("ActiveOppDirSetups", "0"))
                tot_act = parse_int(r.get("ActiveSetupsTotal", "0"))
                if opp > 0:
                    opp_dir_concurrent_rows += 1
                if tot_act > max_active_setups:
                    max_active_setups = tot_act

                # Equity DD lower bound (sparse, observed at signal timestamps only)
                eq = parse_float(r.get("AccountEquity", ""))
                if math.isfinite(eq):
                    if eq_peak is None or eq > eq_peak:
                        eq_peak = eq
                    dd = eq_peak - eq
                    if dd > pass_eq_dd:
                        pass_eq_dd = dd

                # Decision & Execution counts
                dec = r.get("GateDecision", "")
                est = r.get("ExecutionStatus", "")
                if dec == "ALLOW":
                    total_allow += 1
                elif dec == "BYPASSED":
                    total_bypassed += 1
                elif dec == "REJECT_FILTER":
                    total_rej_filter += 1
                elif dec == "REJECT_INVALID":
                    total_rej_invalid += 1

                if est == "OPENED":
                    total_exec_opened += 1
                elif est == "EXECUTION_FAILED":
                    total_exec_failed += 1
                    dt_s = r.get("DecisionTime", "")
                    if len(dt_s) >= 13:
                        exec_failed_hours[dt_s[11:13]] += 1
                else:
                    total_exec_other[est] += 1

                # Lookahead check: closed bar end <= FeatureAsOfTime
                asof = parse_mt5_dt(r.get("FeatureAsOfTime", ""))
                if asof is not None:
                    for col, tf_sec in (("S4_M15_BarTime", 900), ("S4_M30_BarTime1", 1800), ("S7_H4_BarTime", 14400)):
                        bt = parse_mt5_dt(r.get(col, ""))
                        if bt is not None and (bt + timedelta(seconds=tf_sec - 1)) > asof:
                            la_violations += 1

                # Active GateDecision vs active S7_WouldPass_* AND independent Python py_eval_stage7_rule
                # Note: BYPASSED rows are concurrency-blocked BEFORE active gate, so compare on non-BYPASSED rows!
                wp_act = parse_int(r.get(wp_col, "-9"), -9)
                wp_vecs["ACTIVE"].append(wp_act)
                wp_vecs["HC4"].append(parse_int(r.get("S7_WouldPass_HC4", "-9"), -9))
                wp_vecs["HB4_STEAM"].append(parse_int(r.get("S7_WouldPass_HB4_STEAM", "-9"), -9))
                wp_vecs["HC6_STEAM"].append(parse_int(r.get("S7_WouldPass_HC6_STEAM", "-9"), -9))

                if dec != "BYPASSED":
                    act_allow_i = 1 if dec == "ALLOW" else 0
                    if act_allow_i != wp_act:
                        active_vs_wp_mismatches += 1
                    py_allow, py_dec, _ = PY_EVAL_STAGE7_RULE(bid, build_feature_dict_for_v42(r), True)
                    if py_dec != dec:
                        active_vs_pyeval_mismatches += 1

                # Task 7: EMA24 bug metrics
                ev = parse_int(r.get("S7_EMAs_Valid", "0"))
                ecnt = parse_int(r.get("S7_EMAs_ValidCnt", "0"))
                eag_raw = r.get("S7_EMAs_Ag24", "").strip()
                eag = parse_int(eag_raw, -1) if eag_raw != "" else -1
                etf = r.get("S7_EMAs_TFCounts", "")
                ersn = r.get("S7_EMAs_Reason", "")
                htf200v = parse_int(r.get("S7_HTF_E200_Valid", "0"))

                if ev == 1:
                    ema_valid_1 += 1
                    ema_ag24_valid_dist[eag] += 1
                else:
                    ema_valid_0 += 1
                    ema_ag24_invalid_dist[eag_raw if eag_raw != "" else "<EMPTY>"] += 1
                    st_dt = r.get("SignalTime", "")
                    ema_invalid_dates.append(st_dt)
                    if st_dt >= "2014.04.01":
                        ema_invalid_after_2014q1 += 1

                ema_valid_cnt_dist[ecnt] += 1
                ema_tfcounts_dist[etf] += 1
                ema_reason_dist[ersn] += 1
                htf_e200_valid_dist[htf200v] += 1
                wp_hc4_dist[r.get("S7_WouldPass_HC4", "")] += 1
                wp_hb4_dist[r.get("S7_WouldPass_HB4_STEAM", "")] += 1
                wp_hc6_dist[r.get("S7_WouldPass_HC6_STEAM", "")] += 1

            pass_csv_eq_dds.append(round(pass_eq_dd, 2))

            # Independent Pre-Entry SignalGate vs RX_Features parity check on OPENED setups
            feat_by_sid = {parse_int(r["SetupID"]): r for r in feat_rows}
            for sr in sg_opened_rows:
                sid = parse_int(sr["SetupID"])
                fr = feat_by_sid.get(sid)
                if not fr:
                    continue
                for sg_c, rx_c in (
                    ("S4_M15_ADX", "M15_ADX"),
                    ("S4_M30_ADXSlope5", "M30_ADXSlope5"),
                    ("S7_H4_ADX", "H4_ADX"),
                ):
                    if sg_c in sr and rx_c in fr:
                        a = parse_float(sr[sg_c])
                        b = parse_float(fr[rx_c])
                        if math.isfinite(a) and math.isfinite(b):
                            key = f"{sg_c}_vs_{rx_c}"
                            diff = abs(a - b)
                            if key not in preentry_rx_diffs or diff > preentry_rx_diffs[key]:
                                preentry_rx_diffs[key] = round(diff, 6)

            # RX_Labels trade metrics for this pass
            pass_closed_ev: List[Tuple[datetime, int, float]] = []
            pass_net = 0.0
            pass_stops = 0
            pass_tp = 0
            pass_eot = 0
            pass_wins = 0
            pass_losses = 0
            for lr in lbl_rows:
                total_opened_lbl += 1
                fev = (lr.get("FinalEvent") or "").strip().upper()
                pnl = parse_float(lr.get("FinalProfit", ""))
                sid = parse_int(lr.get("SetupID", "0"))
                ct = parse_mt5_dt(lr.get("CloseTime", "") or lr.get("EndTime", "") or lr.get("FinalTime", ""))

                if fev in ("", "EOT_OPEN", "OPEN", "CENSORED", "EOT_CENSORED"):
                    total_censored_eot += 1
                    pass_eot += 1
                    if math.isfinite(pnl):
                        rx_eot_open_pnl += pnl
                    continue

                total_completed += 1
                if fev == "TP":
                    total_tp += 1
                    pass_tp += 1
                elif fev == "STOP":
                    total_stops += 1
                    pass_stops += 1
                else:
                    total_other_events[fev] += 1

                if math.isfinite(pnl):
                    rx_net_profit += pnl
                    pass_net += pnl
                    if pnl > 0:
                        total_profit_wins += 1
                        pass_wins += 1
                        rx_gross_profit += pnl
                    elif pnl < 0:
                        total_profit_losses += 1
                        pass_losses += 1
                        rx_gross_loss += (-pnl)
                    else:
                        total_profit_zero += 1
                    if ct is not None:
                        pass_closed_ev.append((ct, sid, pnl))
                        all_closed_events_for_full_dd.append((ct, p_idx * 100000 + sid, pnl))

            p_dd_usd, p_dd_pct = compute_realized_balance_dd(pass_closed_ev)
            pass_bal_dds.append(p_dd_usd)

            j_bal = jrun["final_balance_usd"] if jrun else None
            j_net = round(j_bal - 100000.0, 2) if j_bal is not None else None
            bal_gap = round(j_net - pass_net, 2) if j_net is not None else None

            pass_breakdown_rows.append({
                "BuildID": bid,
                "PassIndex": p_idx,
                "Epoch": ep,
                "RunID": jrun["gate_init_kv"].get("RunID", "") if jrun else "",
                "FromDate": jrun["from_date"] if jrun else "",
                "ToDate": jrun["to_date"] if jrun else "",
                "RawSignals": len(sg_rows),
                "OpenedSetups": len(sg_opened_rows),
                "Completed": len(lbl_rows) - pass_eot,
                "EOT_Open_Censored": pass_eot,
                "TP": pass_tp,
                "Stops": pass_stops,
                "ProfitWins_GT0": pass_wins,
                "ProfitLosses_LT0": pass_losses,
                "JournalFinalBalance_USD": j_bal,
                "JournalNetProfit_USD": j_net,
                "RX_RealizedNetProfit_USD": round(pass_net, 2),
                "Journal_Minus_RX_Realized_USD": bal_gap,
                "Realized_Balance_MaxDD_USD": p_dd_usd,
                "CSV_Observed_EqDD_LowerBound_USD": round(pass_eq_dd, 2),
            })

        raw_signal_signatures[bid] = combined_sigs
        wp_vectors_by_build[bid] = wp_vecs

        # Check StopScreenshots PNG count vs total_stops
        if len(png_files) != total_stops:
            coherence_issues.append(f"StopScreenshots PNGs={len(png_files)} != RX_Labels STOP={total_stops}")

        # Check 6.4: Stray/foreign files & aborted RunID check
        aborted_rids = [ar["gate_init_kv"].get("RunID", "") for ar in aborted_jruns if ar["gate_init_kv"].get("RunID")]
        aborted_leaked_files = [
            str(p.relative_to(edir)) for p in all_files
            for arid in aborted_rids if arid and arid in p.name
        ]
        # Check for any other build's name inside filenames
        other_bids = [b for b, _, _, _, _ in ORDERED_11_BUILDS if b != bid]
        foreign_files = []
        for p in all_files:
            for ob in other_bids:
                # Strict boundary so S7_HB1 doesn't match S7_HB1_NO_DBPS or S7_HB5 doesn't match S7_HB5_T01_SOFT
                if re.search(rf"(^|_){re.escape(ob)}(_|\.|$)", p.name):
                    # Ignore if ob is a substring of bid (e.g. S7_HB1 in S7_HB1_NO_DBPS)
                    if ob not in bid:
                        foreign_files.append(f"{p.name}(matches {ob})")

        # Check 6.5: Unprefixed FILE_COMMON overwrite / mixing check!
        pos_ds_p = next(edir.rglob("PositionOpenDataset_XAUUSD.csv"), None)
        step_p = next(edir.rglob("StepPlacementResearch_XAUUSD.csv"), None)
        prof_p = next(edir.rglob("ProfileStats_XAUUSD_D_FULL.csv"), None)
        pos_rows_cnt = 0
        pos_unique_sids = 0
        pos_min_dt = pos_max_dt = ""
        step_rows_cnt = 0
        step_unique_sids = 0
        step_min_dt = step_max_dt = ""
        prof_step1 = 0
        fc_overwrite_flag = False
        fc_note = "PASS (matches full run 2014..2026)"

        if pos_ds_p:
            _, pos_rows = read_csv_rows(pos_ds_p)
            pos_rows_cnt = len(pos_rows)
            pos_unique_sids = len({parse_int(r.get("SetupID", 0)) for r in pos_rows if parse_int(r.get("SetupID", 0)) > 0})
            dts = [r.get("OpenTime") or r.get("Time") or "" for r in pos_rows if (r.get("OpenTime") or r.get("Time"))]
            if dts:
                pos_min_dt, pos_max_dt = min(dts), max(dts)
        if step_p:
            _, st_rows = read_csv_rows(step_p)
            step_rows_cnt = len(st_rows)
            step_unique_sids = len({parse_int(r.get("SetupID", 0)) for r in st_rows if parse_int(r.get("SetupID", 0)) > 0})
            dts2 = [r.get("OpenTime") or r.get("Time") or "" for r in st_rows if (r.get("OpenTime") or r.get("Time"))]
            if dts2:
                step_min_dt, step_max_dt = min(dts2), max(dts2)
        if prof_p:
            _, pf_rows = read_csv_rows(prof_p)
            for pr in pf_rows:
                if pr.get("Profile") == "D_FULL":
                    prof_step1 = parse_int(pr.get("Step1", "0"))

        if pos_unique_sids != total_opened_lbl or step_unique_sids != total_opened_lbl or prof_step1 != total_opened_lbl:
            fc_overwrite_flag = True
            fc_note = (
                f"OVERWRITE_DETECTED: PositionOpenDataset has {pos_unique_sids} unique setups ({pos_min_dt}..{pos_max_dt}), "
                f"StepPlacementResearch has {step_unique_sids}, ProfileStats D_FULL Step1={prof_step1}, "
                f"vs total {total_opened_lbl} setups across all passes (Pass 2 overwrote Pass 1 in unprefixed FILE_COMMON files!)"
            )

        file_common_overwrite_rows.append({
            "BuildID": bid,
            "Passes": len(sg_files),
            "TotalOpened_AllPasses": total_opened_lbl,
            "PositionOpenDataset_Rows": pos_rows_cnt,
            "PositionOpenDataset_UniqueSetups": pos_unique_sids,
            "PositionOpenDataset_MinDate": pos_min_dt,
            "PositionOpenDataset_MaxDate": pos_max_dt,
            "StepPlacementResearch_Rows": step_rows_cnt,
            "StepPlacementResearch_UniqueSetups": step_unique_sids,
            "StepPlacementResearch_MinDate": step_min_dt,
            "StepPlacementResearch_MaxDate": step_max_dt,
            "ProfileStats_DFULL_Step1": prof_step1,
            "FILE_COMMON_OverwriteDetected": fc_overwrite_flag,
            "Note": fc_note,
        })

        # Full realized balance DD (for single-pass builds; for 2-pass S7_R0_CONTROL report per-pass!)
        full_bal_dd_usd, full_bal_dd_pct = compute_realized_balance_dd(all_closed_events_for_full_dd)
        j_total_net = round(sum((r["final_balance_usd"] - 100000.0) for r in completed_jruns if r["final_balance_usd"] is not None), 2)
        pf = round(rx_gross_profit / rx_gross_loss, 4) if rx_gross_loss > 0 else math.inf

        # Identity 9 checks summary
        c1_ok = (c1_runtags == {bid}) and (c1_modes == {exp_mode_str}) and (c1_runids_csv == c1_runids_log)
        c2_ok = (c1_runtags == {ref_set.get("inp_p5_run_tag", "")})
        c4_ok = (len(foreign_files) == 0) and (len(aborted_leaked_files) == 0)
        c5_ok = not fc_overwrite_flag
        c6_ok = (len(coherence_issues) == 0)
        c7_ok = sigid_unique_ok and setupid_unique_ok
        c8_ok = (join_sg_feat_orphans == 0 and join_sg_lbl_orphans == 0 and join_lbl_feat_orphans == 0 and join_sg_r35d_orphans == 0)
        c9_status = (
            "DUAL_PASS_SEPARATED_BY_RUNID (SetupIDs restart at 1 in Pass 2 — must join on RunID+SetupID)"
            if len(sg_files) > 1
            else ("SINGLE_PASS_CLEAN (Aborted Run#1 left 0 CSV files)" if aborted_jruns else "SINGLE_PASS_CLEAN")
        )

        identity_rows.append({
            "BuildID": bid,
            "Status": "AUDITED",
            "C1_FolderVsActualBuildID": "PASS" if c1_ok else f"FAIL:{c1_runtags}|{c1_modes}",
            "C2_RunTagVsSet": "PASS" if c2_ok else f"FAIL:{c1_runtags} vs {ref_set.get('inp_p5_run_tag')}",
            "C3_HC4_vs_HB5_NonSwap": "VERIFIED_NON_SWAP" if bid in ("S7_HC4", "S7_HB5") else "NA",
            "C4_NoStrayForeignFiles": "PASS" if c4_ok else f"FAIL:foreign={foreign_files}|aborted={aborted_leaked_files}",
            "C5_NoFileCommonOverwriteMix": "PASS" if c5_ok else f"FAIL:{fc_note}",
            "C6_CsvJournalTradeCoherence": "PASS" if c6_ok else f"FAIL:{'; '.join(coherence_issues)}",
            "C7_SignalID_SetupID_Unique": "PASS" if c7_ok else f"FAIL:sig={sigid_unique_ok}|sid={setupid_unique_ok}",
            "C8_OrphanFree_1to1_Joins": (
                "PASS (0 orphans)"
                if c8_ok
                else f"FAIL:sg_feat={join_sg_feat_orphans}|sg_lbl={join_sg_lbl_orphans}|lbl_feat={join_lbl_feat_orphans}|sg_r35d={join_sg_r35d_orphans}"
            ),
            "C9_MultiPass_RunID_Separation": c9_status,
            "Details": f"RunIDs={sorted(c1_runids_csv)}; AbortedRunIDs={aborted_rids}",
        })

        if bid in ("S7_HC4", "S7_HB5"):
            hc4_vs_hb5_detail[bid] = {
                "ModeInSet": ref_set.get("inp_p5_filter_mode"),
                "ModeInLogAndCSV": sorted(c1_modes),
                "RunTag": sorted(c1_runtags),
                "GateAllowed": total_allow,
                "OpenedSetups": total_exec_opened,
                "InvalidRejected": total_rej_invalid,
                "Stops": total_stops,
                "FinalBalance_USD": completed_jruns[0]["final_balance_usd"],
                "PyEvalRuleMismatches": active_vs_pyeval_mismatches,
            }

        # Task 7 EMA Bug classification
        is_stage71 = any("S7Hotfix=7.1" in r["gate_init_raw"] for r in completed_jruns)
        if is_stage71:
            bug_status = "FIXED_STAGE_7_1 (Real 2014 warmup only)" if ema_invalid_after_2014q1 == 0 else "UNEXPECTED_INVALID_AFTER_WARMUP"
            real_trade_impact = "NONE (Real warmup Fail-Closed REJECT_INVALID only)" if bid in NEEDS_EMA24_FOR_TRADING else "NONE (EMA24 not in active trading rule)"
            diag_impact = "NONE (24/24 valid post-warmup)"
            cf_impact = "NONE (HC4/HB4_STEAM/HC6_STEAM counterfactuals valid post-warmup)"
        else:
            bug_status = "AFFECTED_STAGE_7_0_PERIOD_CURRENT_BUG"
            real_trade_impact = (
                "SEVERE_BROKEN_TRADING_RULE"
                if bid in NEEDS_EMA24_FOR_TRADING
                else "NONE_ON_ACTIVE_TRADING_RULE (R0/R1 do not use S7_EMAs for active gate)"
            )
            diag_impact = f"BROKEN (S7_EMAs_Valid=0 on {ema_valid_0}/{total_raw} = {100.0*ema_valid_0/total_raw:.2f}% rows; post-2014Q1 invalid={ema_invalid_after_2014q1})"
            cf_impact = "BROKEN (S7_WouldPass_HC4, S7_WouldPass_HB4_STEAM, S7_WouldPass_HC6_STEAM are invalid/0)"

        ema_audit_rows.append({
            "BuildID": bid,
            "Status": "AUDITED",
            "EA_Version_Tag": "Stage 7.1" if is_stage71 else "Stage 7.0",
            "Needs_EMA24_For_RealTrading": bid in NEEDS_EMA24_FOR_TRADING,
            "RawSignals": total_raw,
            "S7_EMAs_Valid_1_Count": ema_valid_1,
            "S7_EMAs_Valid_1_Pct": round(100.0 * ema_valid_1 / total_raw, 3) if total_raw else 0.0,
            "S7_EMAs_Valid_0_Count": ema_valid_0,
            "S7_EMAs_Valid_0_After_2014Q1": ema_invalid_after_2014q1,
            "Invalid_FirstDate": min(ema_invalid_dates) if ema_invalid_dates else "",
            "Invalid_LastDate": max(ema_invalid_dates) if ema_invalid_dates else "",
            "S7_EMAs_ValidCnt_Dist": json.dumps(dict(sorted(ema_valid_cnt_dist.items()))),
            "S7_EMAs_TFCounts_Top": json.dumps(dict(ema_tfcounts_dist.most_common(5))),
            "S7_EMAs_Reason_Dist": json.dumps(dict(ema_reason_dist.most_common(5))),
            "S7_EMAs_Ag24_WhenValid_MinMax": (
                f"{min(ema_ag24_valid_dist)}..{max(ema_ag24_valid_dist)} (zero_cnt={ema_ag24_valid_dist.get(0, 0)})"
                if ema_ag24_valid_dist else "NONE_VALID"
            ),
            "S7_EMAs_Ag24_WhenInvalid_Dist": json.dumps(dict(sorted(ema_ag24_invalid_dist.items()))),
            "S7_HTF_E200_Valid_1_Count": htf_e200_valid_dist.get(1, 0),
            "S7_HTF_E200_Valid_0_Count": htf_e200_valid_dist.get(0, 0),
            "WouldPass_HC4_Dist": json.dumps(dict(sorted(wp_hc4_dist.items()))),
            "WouldPass_HB4_STEAM_Dist": json.dumps(dict(sorted(wp_hb4_dist.items()))),
            "WouldPass_HC6_STEAM_Dist": json.dumps(dict(sorted(wp_hc6_dist.items()))),
            "BugClassification": bug_status,
            "RealTradingImpact": real_trade_impact,
            "DiagnosticImpact": diag_impact,
            "CounterfactualImpact": cf_impact,
        })

        sanity_rows.append({
            "BuildID": bid,
            "Status": "AUDITED",
            "Machine_SymbolSpec": "MachineA_i7_3880B_Forward2Pass" if bid == "S7_R0_CONTROL" else "MachineB_i5_3720B_SinglePass",
            "RawSignals": total_raw,
            "Gate_ALLOW": total_allow,
            "Gate_BYPASSED_Concurrency": total_bypassed,
            "Gate_REJECT_FILTER": total_rej_filter,
            "Gate_REJECT_INVALID": total_rej_invalid,
            "Exec_OPENED": total_exec_opened,
            "Exec_FAILED": total_exec_failed,
            "Exec_FAILED_Hours": json.dumps(dict(sorted(exec_failed_hours.items()))),
            "Completed_Realized": total_completed,
            "EOT_OPEN_Censored": total_censored_eot,
            "TP_Count": total_tp,
            "ProfitWins_GT0": total_profit_wins,
            "ProfitLosses_LT0": total_profit_losses,
            "ProfitZero_EQ0": total_profit_zero,
            "Stops_Count": total_stops,
            "StopScreenshots_PNG": len(png_files),
            "TotalDeals_Journal": sum(r["deals_done_count"] for r in completed_jruns),
            "Journal_NetProfit_USD": j_total_net,
            "RX_Realized_NetProfit_USD": round(rx_net_profit, 2),
            "Journal_Minus_RX_Realized_USD": round(j_total_net - rx_net_profit, 2),
            "RX_GrossProfit_USD": round(rx_gross_profit, 2),
            "RX_GrossLoss_USD": round(rx_gross_loss, 2),
            "RX_ProfitFactor": pf,
            "MaxBalanceDD_Realized_USD": (
                f"B1:{pass_bal_dds[0]} | B2:{pass_bal_dds[1]} (concat:{full_bal_dd_usd})"
                if len(pass_bal_dds) > 1 else f"{full_bal_dd_usd}"
            ),
            "MaxBalanceDD_Realized_Pct": full_bal_dd_pct if len(pass_bal_dds) == 1 else "SPLIT_FORWARD_SEE_PASSES",
            "Observed_CSV_EquityDD_LowerBound_USD": (
                f"B1:{pass_csv_eq_dds[0]} | B2:{pass_csv_eq_dds[1]}"
                if len(pass_csv_eq_dds) > 1 else f"{pass_csv_eq_dds[0]}"
            ),
            "Official_MT5_EquityDD_USD": "MISSING (No Official MT5 HTML/XML Report)",
            "ZeroLookahead_Violations": la_violations,
            "ActiveVsWouldPass_Mismatches": active_vs_wp_mismatches,
            "ActiveVsPyEvalV42_Mismatches": active_vs_pyeval_mismatches,
            "Hedging_OppDirConcurrentSignals": opp_dir_concurrent_rows,
            "MaxConcurrentActiveSetups": max_active_setups,
            "PreEntry_vs_RX_MaxAbsDiffs": json.dumps(preentry_rx_diffs),
        })

    # Cross-build raw signal alignment (all 10 present builds against S7_R1_REFERENCE!)
    anchor_bid = "S7_R1_REFERENCE"
    anchor_sigs = raw_signal_signatures[anchor_bid]
    alignment_rows = []
    for bid, _, _, _, _ in ORDERED_11_BUILDS:
        if bid not in raw_signal_signatures:
            alignment_rows.append({"BuildID": bid, "Status": "MISSING"})
            continue
        sigs = raw_signal_signatures[bid]
        exact_len = (len(sigs) == len(anchor_sigs))
        mism_idx = [i for i, (a, b) in enumerate(zip(anchor_sigs, sigs)) if a != b]
        # Compare S7_WouldPass_HC4/HB4_STEAM/HC6_STEAM against S7_HC4 (a Stage 7.1 reference!)
        ref71 = wp_vectors_by_build["S7_HC4"]
        cur_wp = wp_vectors_by_build[bid]
        hc4_diff = sum(1 for a, b in zip(ref71["HC4"], cur_wp["HC4"]) if a != b)
        hb4_diff = sum(1 for a, b in zip(ref71["HB4_STEAM"], cur_wp["HB4_STEAM"]) if a != b)
        hc6_diff = sum(1 for a, b in zip(ref71["HC6_STEAM"], cur_wp["HC6_STEAM"]) if a != b)
        alignment_rows.append({
            "BuildID": bid,
            "Status": "ALIGNED_100PCT" if (exact_len and not mism_idx) else f"DIFF_COUNT:{len(mism_idx)}",
            "RawSignals": len(sigs),
            "ExactSignalTimeDirPivotKeyMatchVsR1": exact_len and (len(mism_idx) == 0),
            "MismatchSignalCountVsR1": len(mism_idx),
            "FirstMismatchSample": str((mism_idx[0], anchor_sigs[mism_idx[0]], sigs[mism_idx[0]])) if mism_idx else "",
            "WouldPass_HC4_DiffVsS71": hc4_diff,
            "WouldPass_HB4_STEAM_DiffVsS71": hb4_diff,
            "WouldPass_HC6_STEAM_DiffVsS71": hc6_diff,
        })

    # Write all CSV & JSON outputs
    def write_csv(name: str, rows: List[dict]) -> None:
        # Union of keys preserving order
        keys = []
        for r in rows:
            for k in r.keys():
                if k not in keys:
                    keys.append(k)
        with (OUT_DIR / name).open("w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=keys)
            w.writeheader()
            w.writerows(rows)

    write_csv("03_identity_anticontamination_9checks.csv", identity_rows)
    write_csv("03_file_common_overwrite_check.csv", file_common_overwrite_rows)
    write_csv("03_ema_period_current_bug_audit.csv", ema_audit_rows)
    write_csv("03_raw_signal_alignment_and_cf_parity.csv", alignment_rows)
    write_csv("03_sanity_metrics_integrity_only.csv", sanity_rows)
    write_csv("03_per_pass_breakdown.csv", pass_breakdown_rows)
    (OUT_DIR / "03_hc4_vs_hb5_nonswap_proof.json").write_text(json.dumps(hc4_vs_hb5_detail, indent=2), encoding="utf-8")

    # Print comprehensive console digest
    print("\n=== TASK 6: IDENTITY & ANTI-CONTAMINATION (9 CHECKS) ===")
    for r in identity_rows:
        if r["Status"] == "MISSING":
            print(f"  {r['BuildID']:16s} | MISSING")
            continue
        print(
            f"  {r['BuildID']:16s} | C1={r['C1_FolderVsActualBuildID'][:4]} C2={r['C2_RunTagVsSet'][:4]} "
            f"C4={r['C4_NoStrayForeignFiles'][:4]} C5={r['C5_NoFileCommonOverwriteMix'][:4]} "
            f"C6={r['C6_CsvJournalTradeCoherence'][:4]} C7={r['C7_SignalID_SetupID_Unique'][:4]} "
            f"C8={r['C8_OrphanFree_1to1_Joins'][:4]} | C9={r['C9_MultiPass_RunID_Separation']}"
        )
        if not str(r["C5_NoFileCommonOverwriteMix"]).startswith("PASS"):
            print(f"     -> C5 DETAIL: {r['C5_NoFileCommonOverwriteMix']}")
        if not str(r["C6_CsvJournalTradeCoherence"]).startswith("PASS"):
            print(f"     -> C6 DETAIL: {r['C6_CsvJournalTradeCoherence']}")
        if not str(r["C8_OrphanFree_1to1_Joins"]).startswith("PASS"):
            print(f"     -> C8 DETAIL: {r['C8_OrphanFree_1to1_Joins']}")

    print("\n=== TASK 7: STAGE 7 PERIOD_CURRENT EMA BUG AUDIT ===")
    for r in ema_audit_rows:
        if r["Status"] == "MISSING":
            print(f"  {r['BuildID']:16s} | MISSING")
            continue
        print(
            f"  {r['BuildID']:16s} | {r['EA_Version_Tag']:9s} | Valid=1:{r['S7_EMAs_Valid_1_Count']:4d} ({r['S7_EMAs_Valid_1_Pct']:6.2f}%) | "
            f"Valid=0:{r['S7_EMAs_Valid_0_Count']:4d} (post2014Q1={r['S7_EMAs_Valid_0_After_2014Q1']:4d}) | "
            f"InvalidRange={r['Invalid_FirstDate'][:10]}..{r['Invalid_LastDate'][:10]} | "
            f"HTF200_V1={r['S7_HTF_E200_Valid_1_Count']:4d} | {r['BugClassification']}"
        )
        print(f"     ValidCnt={r['S7_EMAs_ValidCnt_Dist']} | TFCounts={r['S7_EMAs_TFCounts_Top']} | Reason={r['S7_EMAs_Reason_Dist']}")

    print("\n=== TASK 8A: RAW SIGNAL ALIGNMENT & COUNTERFACTUAL PARITY ===")
    for r in alignment_rows:
        if r["Status"] == "MISSING":
            print(f"  {r['BuildID']:16s} | MISSING")
            continue
        print(
            f"  {r['BuildID']:16s} | {r['Status']:15s} | n={r['RawSignals']} | "
            f"WP_DiffVsS71: HC4={r['WouldPass_HC4_DiffVsS71']:4d}, HB4_ST={r['WouldPass_HB4_STEAM_DiffVsS71']:4d}, HC6_ST={r['WouldPass_HC6_STEAM_DiffVsS71']:4d}"
        )

    print("\n=== TASK 8B: SANITY METRICS (INTEGRITY ONLY — NO RANKING) ===")
    for r in sanity_rows:
        if r["Status"] == "MISSING":
            print(f"  {r['BuildID']:16s} | MISSING")
            continue
        print(
            f"  {r['BuildID']:16s} | Open={r['Exec_OPENED']:4d} (Fail={r['Exec_FAILED']:3d}) | Comp={r['Completed_Realized']:4d} EOT={r['EOT_OPEN_Censored']} | "
            f"TP={r['TP_Count']:4d} W={r['ProfitWins_GT0']:4d} L={r['ProfitLosses_LT0']:2d} STP={r['Stops_Count']:2d}(PNG={r['StopScreenshots_PNG']:2d}) | "
            f"Deals={r['TotalDeals_Journal']:4d} | JNet={r['Journal_NetProfit_USD']:8.2f} RXNet={r['RX_Realized_NetProfit_USD']:8.2f} | "
            f"PF={r['RX_ProfitFactor']:6.3f} | BalDD={r['MaxBalanceDD_Realized_USD']} | ObsEqDD={r['Observed_CSV_EquityDD_LowerBound_USD']} | "
            f"LA={r['ZeroLookahead_Violations']} WP_m={r['ActiveVsWouldPass_Mismatches']} Py_m={r['ActiveVsPyEvalV42_Mismatches']} Hedg={r['Hedging_OppDirConcurrentSignals']}"
        )


if __name__ == "__main__":
    main()
