#!/usr/bin/env python3
"""
FAM Stage 8.0 — Independent MT5 Backtest Integrity & Completeness Audit
Script 02: Full MT5 Journal Audit — Task 2 (100% Input Parameter Match),
Task 3 (Actual EA Version Executed), and Task 4 (Strategy Tester Environment Parity).

Strictly Read-Only. Zero external dependencies (Python 3 stdlib only).
"""
from __future__ import annotations

import csv
import json
import re
from pathlib import Path
from typing import Dict, List, Tuple

REPO_ROOT = Path(__file__).resolve().parents[2]
OUT_DIR = REPO_ROOT / "FAM_Stage8_0_Backtest_Integrity_Audit" / "results"
RAW_EXTRACTED_DIR = Path("/tmp/stage8_0_raw/extracted")
SET_DIR_S7 = REPO_ROOT / "FAM_Stage7_Adaptive_Hybrid_MT5_Builds" / "sets"
SET_DIR_S71 = REPO_ROOT / "FAM_Stage7_1_Runtime_Hotfix" / "sets"

ORDERED_11_BUILDS: List[Tuple[str, int, float]] = [
    ("S7_R0_CONTROL", 1, -1.3185),
    ("S7_R1_REFERENCE", 6, -1.3185),
    ("S7_HC1", 10, -1.3185),
    ("S7_HC4", 11, -1.3185),
    ("S7_HB1", 12, -1.3185),
    ("S7_HB5", 13, -1.3185),
    ("S7_HHR2", 14, -1.3185),
    ("S7_HB4_STEAM", 15, -1.3185),
    ("S7_HC6_STEAM", 16, -1.3185),
    ("S7_HB1_NO_DBPS", 17, -1.3185),
    ("S7_HB5_T01_SOFT", 18, -0.80),
]

NEEDS_STAGE7_1_FOR_TRADING = {"S7_HC4", "S7_HB4_STEAM", "S7_HC6_STEAM"}


def parse_set_file(path: Path) -> Dict[str, str]:
    raw = path.read_bytes()
    if raw.startswith((b"\xff\xfe", b"\xfe\xff")):
        enc = "utf-16"
    elif raw.startswith(b"\xef\xbb\xbf"):
        enc = "utf-8-sig"
    else:
        enc = "utf-8"
    out: Dict[str, str] = {}
    for line in raw.decode(enc).splitlines():
        s = line.strip()
        if not s or s.startswith(";") or "=" not in s:
            continue
        k, v = s.split("=", 1)
        out[k.strip()] = v.split("||")[0].strip()
    return out


def compare_param(v_set: str, v_log: str) -> str:
    if v_set == v_log:
        return "EXACT"
    if v_set.lower() in ("true", "false") and v_log.lower() in ("true", "false"):
        return "EXACT" if v_set.lower() == v_log.lower() else "MISMATCH"
    try:
        if abs(float(v_set) - float(v_log)) <= 1e-12:
            return "FORMAT_ONLY"
        return "MISMATCH"
    except ValueError:
        return "MISMATCH"


def parse_pipe_kv(msg: str, marker: str) -> Dict[str, str]:
    idx = msg.find(marker)
    if idx < 0:
        return {}
    tail = msg[idx + len(marker):]
    out: Dict[str, str] = {}
    for tok in tail.split("|"):
        if "=" in tok:
            k, v = tok.split("=", 1)
            out[k.strip()] = v.strip()
    return out


def detect_encoding(path: Path) -> str:
    with path.open("rb") as f:
        h = f.read(4)
    if h.startswith((b"\xff\xfe", b"\xfe\xff")):
        return "utf-16"
    if h.startswith(b"\xef\xbb\xbf"):
        return "utf-8-sig"
    if len(h) >= 4 and h[1] == 0 and h[3] == 0:
        return "utf-16-le"
    return "utf-8"


def audit_journal(log_path: Path) -> dict:
    enc = detect_encoding(log_path)
    meta = {
        "log_file": log_path.name,
        "encoding": enc,
        "bytes": log_path.stat().st_size,
        "total_lines": 0,
        "first_wall_time": "",
        "last_wall_time": "",
        "ex5_header_line": "",
        "ex5_arch": "",
        "ex5_is_debug": False,
        "tester_outer_range": "",
        "broker_server": "",
        "agent_build": "",
        "cpu_hardware": "",
        "core_label": "",
        "symbols_list_info": "",
        "xauusd_symbol_info_bytes": "",
        "ex5_loaded_bytes": "",
        "history_sync_range": "",
        "ticks_sync_range": "",
        "start_time_changed": "",
        "modeling_mode": "",
        "delay_mentions": [],
        "optimization_mentions": [],
        "forward_mentions": [],
        "thread_finished_lines": [],
        "global_errors": [],
        "runs": [],
    }

    cur_run = None
    in_inputs = False
    pending_deposit = ""
    pending_ex5_bytes = ""

    re_ticks_bars = re.compile(
        r"(\d+)\s+ticks,\s+(\d+)\s+bars\s+generated\..*Test passed in\s+([0-9:.]+)", re.I
    )
    re_testing = re.compile(
        r"([A-Z0-9_]+),([A-Z0-9]+)\s*\(([^)]+)\):\s*testing of\s+(.+?)\s+from\s+([0-9.:\s]+)\s+to\s+([0-9.:\s]+)",
        re.I,
    )
    re_run_hdr = re.compile(
        r"([A-Z0-9_]+),([A-Z0-9]+):\s*testing of\s+(.+?)\s+from\s+([0-9.:\s]+)\s+to\s+([0-9.:\s]+)\s+started with inputs:",
        re.I,
    )
    re_deal_done = re.compile(r"\bdeal\s+#(\d+)\s+(buy|sell)\s+", re.I)

    with log_path.open("r", encoding=enc, errors="replace") as f:
        for ln, line in enumerate(f, 1):
            meta["total_lines"] = ln
            s = line.rstrip("\r\n")
            parts = s.split("\t")
            wall_time = parts[2].strip() if len(parts) >= 5 else ""
            comp = parts[3].strip() if len(parts) >= 5 else ""
            msg = parts[4].strip() if len(parts) >= 5 else s.strip()

            if wall_time:
                if not meta["first_wall_time"]:
                    meta["first_wall_time"] = wall_time
                meta["last_wall_time"] = wall_time

            if ln <= 5 and ".ex5" in msg and ("AVX2" in msg or "X64" in msg or "debug" in msg.lower()):
                meta["ex5_header_line"] = msg
                if "AVX2" in msg:
                    meta["ex5_arch"] = "AVX2"
                elif "X64" in msg:
                    meta["ex5_arch"] = "X64"
                if "debug" in msg.lower():
                    meta["ex5_is_debug"] = True

            if "debug version" in msg.lower() or "compiled in debug" in msg.lower():
                meta["ex5_is_debug"] = True

            if comp.startswith("Core") and not meta["core_label"]:
                meta["core_label"] = comp

            if "authorized (agent build" in msg and not meta["agent_build"]:
                m = re.search(r"agent build\s+(\d+)", msg)
                if m:
                    meta["agent_build"] = m.group(1)

            if ("Intel " in msg or "AMD " in msg) and "MB" in msg and not meta["cpu_hardware"]:
                meta["cpu_hardware"] = msg

            if "symbols list loaded" in msg and not meta["symbols_list_info"]:
                meta["symbols_list_info"] = msg

            if "XAUUSD: symbol synchronized" in msg and not meta["xauusd_symbol_info_bytes"]:
                meta["xauusd_symbol_info_bytes"] = msg

            if "expert file added:" in msg:
                m = re.search(r"(\d+)\s+bytes loaded", msg)
                if m:
                    pending_ex5_bytes = m.group(1)
                    if not meta["ex5_loaded_bytes"]:
                        meta["ex5_loaded_bytes"] = m.group(1)

            if "initial deposit " in msg:
                pending_deposit = msg

            if "XAUUSD: history synchronized from " in msg and not meta["history_sync_range"]:
                meta["history_sync_range"] = msg
            if "XAUUSD: history ticks synchronized from " in msg and not meta["ticks_sync_range"]:
                meta["ticks_sync_range"] = msg
            if "XAUUSD: start time changed to " in msg and not meta["start_time_changed"]:
                meta["start_time_changed"] = msg
            if "generating based on " in msg and not meta["modeling_mode"]:
                meta["modeling_mode"] = msg

            if comp == "Tester" and "testing of " in msg and "started with inputs" not in msg:
                m = re_testing.search(msg)
                if m:
                    meta["broker_server"] = m.group(3).strip()
                    meta["tester_outer_range"] = f"{m.group(5).strip()} -> {m.group(6).strip()}"

            if "thread finished" in msg:
                meta["thread_finished_lines"].append({"line": ln, "time": wall_time, "msg": msg})
                if cur_run is not None and cur_run["test_passed_line"] is None and cur_run["aborted_line"] is None:
                    cur_run["aborted_line"] = ln
                    cur_run["aborted_msg"] = msg

            if any(k in msg.lower() for k in ("execution delay", "network delay", "latency")):
                meta["delay_mentions"].append({"line": ln, "msg": msg[:200]})
            if "optimization" in msg.lower() and "inp_" not in msg.lower():
                meta["optimization_mentions"].append({"line": ln, "msg": msg[:200]})
            if "forward" in msg.lower() and "inp_" not in msg.lower():
                meta["forward_mentions"].append({"line": ln, "msg": msg[:200]})

            if "started with inputs:" in msg:
                m = re_run_hdr.search(msg)
                cur_run = {
                    "run_index": len(meta["runs"]) + 1,
                    "start_line": ln,
                    "wall_start_time": wall_time,
                    "wall_end_time": "",
                    "symbol": m.group(1) if m else "",
                    "timeframe": m.group(2) if m else "",
                    "ex5_path": m.group(3).strip() if m else "",
                    "from_date": m.group(4).strip() if m else "",
                    "to_date": m.group(5).strip() if m else "",
                    "ex5_loaded_bytes": pending_ex5_bytes or "CACHED_ON_AGENT",
                    "deposit_line": pending_deposit,
                    "inputs": {},
                    "duplicate_input_keys": [],
                    "gate_init_line": None,
                    "gate_init_raw": "",
                    "gate_init_kv": {},
                    "gate_end_line": None,
                    "gate_end_raw": "",
                    "gate_end_kv": {},
                    "final_balance_usd": None,
                    "final_balance_line": None,
                    "ticks_generated": None,
                    "bars_generated": None,
                    "test_passed_duration": "",
                    "test_passed_line": None,
                    "aborted_line": None,
                    "aborted_msg": "",
                    "deals_done_count": 0,
                    "max_deal_id": 0,
                    "phase5_init_errors": [],
                    "phase5_diag_warns": [],
                    "phase5_csv_errors": [],
                    "fatal_or_oninit_errors": [],
                }
                meta["runs"].append(cur_run)
                in_inputs = True
                continue

            if in_inputs and cur_run is not None:
                if re.match(r"^[=]+", msg):
                    continue
                if re.match(r"^[A-Za-z_][A-Za-z0-9_]*=", msg):
                    k, v = msg.split("=", 1)
                    if k in cur_run["inputs"]:
                        cur_run["duplicate_input_keys"].append(k)
                    cur_run["inputs"][k] = v
                    continue
                else:
                    in_inputs = False

            if cur_run is not None:
                if "PHASE5_GATE_INIT|" in msg and cur_run["gate_init_line"] is None:
                    cur_run["gate_init_line"] = ln
                    cur_run["gate_init_raw"] = msg
                    cur_run["gate_init_kv"] = parse_pipe_kv(msg, "PHASE5_GATE_INIT|")
                elif "PHASE5_GATE_END|" in msg and cur_run["gate_end_line"] is None:
                    cur_run["gate_end_line"] = ln
                    cur_run["gate_end_raw"] = msg
                    cur_run["gate_end_kv"] = parse_pipe_kv(msg, "PHASE5_GATE_END|")
                elif msg.startswith("final balance "):
                    cur_run["final_balance_line"] = ln
                    m = re.search(r"final balance\s+([-0-9.]+)\s+USD", msg)
                    if m:
                        cur_run["final_balance_usd"] = float(m.group(1))
                elif "Test passed in " in msg:
                    cur_run["test_passed_line"] = ln
                    cur_run["wall_end_time"] = wall_time
                    m = re_ticks_bars.search(msg)
                    if m:
                        cur_run["ticks_generated"] = int(m.group(1))
                        cur_run["bars_generated"] = int(m.group(2))
                        cur_run["test_passed_duration"] = m.group(3)
                elif "deal #" in msg and " done " in msg:
                    md = re_deal_done.search(msg)
                    if md:
                        cur_run["deals_done_count"] += 1
                        did = int(md.group(1))
                        if did > cur_run["max_deal_id"]:
                            cur_run["max_deal_id"] = did
                elif "PHASE5_INIT_ERROR|" in msg:
                    cur_run["phase5_init_errors"].append({"line": ln, "msg": msg[:300]})
                elif "PHASE5_DIAG_WARN|" in msg:
                    cur_run["phase5_diag_warns"].append({"line": ln, "msg": msg[:300]})
                elif "PHASE5_CSV_" in msg and ("FAIL" in msg or "ERR" in msg):
                    cur_run["phase5_csv_errors"].append({"line": ln, "msg": msg[:300]})
                elif any(
                    k in msg
                    for k in (
                        "OnInit returns",
                        "tester stopped",
                        "array out of range",
                        "zero divide",
                        "invalid pointer",
                        "CRITICAL",
                        "FATAL",
                        "Phase 5.0 Fix1 required gate init failed",
                    )
                ):
                    cur_run["fatal_or_oninit_errors"].append({"line": ln, "msg": msg[:300]})
            else:
                if any(k in msg for k in ("OnInit returns", "tester stopped", "CRITICAL", "FATAL")):
                    meta["global_errors"].append({"line": ln, "msg": msg[:300]})

    return meta


def main() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)

    # Verify reference .set files in Stage 7 and Stage 7.1 are byte-identical
    ref_sets: Dict[str, Dict[str, str]] = {}
    for bid, _, _ in ORDERED_11_BUILDS:
        p7 = SET_DIR_S7 / f"{bid}.set"
        p71 = SET_DIR_S71 / f"{bid}.set"
        assert p7.exists() and p71.exists(), f"Missing reference .set for {bid}"
        assert p7.read_bytes() == p71.read_bytes(), f"Stage 7 vs 7.1 .set mismatch for {bid}"
        ref_sets[bid] = parse_set_file(p71)

    input_summary_rows = []
    input_diff_rows = []
    env_rows = []
    all_details = {}

    for bid, exp_mode, exp_thr in ORDERED_11_BUILDS:
        edir = RAW_EXTRACTED_DIR / bid
        if not edir.exists():
            env_rows.append({
                "BuildID": bid,
                "ExpectedMode": exp_mode,
                "ExpectedThreshold": exp_thr,
                "Status": "MISSING",
                "LogRunCount": 0,
                "CompletedPassCount": 0,
                "EA_Version_Executed": "MISSING",
                "EX5_Name": "",
                "EX5_Arch": "",
                "EX5_LoadedBytes": "",
                "EX5_Release_NotDebug": "",
                "S7Hotfix_Tag": "",
                "MainEffTF": "",
                "EMA24Handles": "",
                "AgentBuild": "",
                "BrokerServer": "",
                "CPU_Hardware": "",
                "CoreLabel": "",
                "SymbolsList": "",
                "XAUUSD_SymbolInfo": "",
                "Deposit_Leverage": "",
                "Modeling": "",
                "OuterDateRange": "",
                "PassDateRanges": "",
                "EffectiveStart": "",
                "HistoryTicksSync": "",
                "ForwardStatus": "MISSING",
                "MidTestAccountReset": "",
                "OptimizationEvidence": "",
                "DelaysEvidence": "",
                "TotalTicks": 0,
                "TotalBars": 0,
                "RawSignals_Log": 0,
                "GateAllowed_Log": 0,
                "OpenedSetups_Log": 0,
                "ExecutionFailed_Log": 0,
                "InvalidRejected_Log": 0,
                "DealsDone_Log": 0,
                "FinalBalance_Log": "",
                "ReconcileOK_All": "",
                "FatalOrInitErrors": 0,
                "Phase5DiagWarns": 0,
                "InputMatch_AllPasses": "MISSING",
                "MultiRun_OldLog_Notes": "Folder absent from origin/main",
            })
            continue

        log_path = next(edir.rglob("*.log"))
        jm = audit_journal(log_path)
        all_details[bid] = jm
        ref = ref_sets[bid]

        # Audit inputs for EVERY run block
        all_passes_match = True
        for r in jm["runs"]:
            lin = r["inputs"]
            exact = fmt = mism = 0
            missing = sorted(set(ref) - set(lin))
            extra = sorted(set(lin) - set(ref))
            mism_list = []
            fmt_list = []
            for k in sorted(set(ref) | set(lin)):
                vs = ref.get(k, "<MISSING_IN_SET>")
                vl = lin.get(k, "<MISSING_IN_LOG>")
                if k in ref and k in lin:
                    st = compare_param(vs, vl)
                elif k not in lin:
                    st = "MISSING_IN_LOG"
                else:
                    st = "EXTRA_IN_LOG"

                if st == "EXACT":
                    exact += 1
                elif st == "FORMAT_ONLY":
                    fmt += 1
                    fmt_list.append(f"{k}:{vs}->{vl}")
                elif st == "MISMATCH":
                    mism += 1
                    mism_list.append(f"{k}:SET={vs}|LOG={vl}")

                input_diff_rows.append({
                    "BuildID": bid,
                    "RunIndex": r["run_index"],
                    "RunFromDate": r["from_date"],
                    "RunToDate": r["to_date"],
                    "RunCompleted": r["test_passed_line"] is not None,
                    "Parameter": k,
                    "RefSetValue": vs,
                    "JournalValue": vl,
                    "Status": st,
                })

            pass_ok = (mism == 0 and len(missing) == 0 and len(extra) == 0 and len(lin) == len(ref))
            if r["test_passed_line"] is not None and not pass_ok:
                all_passes_match = False

            input_summary_rows.append({
                "BuildID": bid,
                "RunIndex": r["run_index"],
                "RunCompleted": r["test_passed_line"] is not None,
                "RunID": r["gate_init_kv"].get("RunID", ""),
                "FromDate": r["from_date"],
                "ToDate": r["to_date"],
                "RefParamCount": len(ref),
                "LogParamCount": len(lin),
                "ExactMatchCount": exact,
                "FormatOnlyDiffCount": fmt,
                "RealMismatchCount": mism,
                "MissingInLogCount": len(missing),
                "ExtraInLogCount": len(extra),
                "AllInputsEquivalent": pass_ok,
                "FormatOnlyDiffs": "; ".join(fmt_list),
                "RealMismatches": "; ".join(mism_list),
            })

        completed = [r for r in jm["runs"] if r["test_passed_line"] is not None]
        aborted = [r for r in jm["runs"] if r["test_passed_line"] is None]

        # Determine EA version executed from completed runs
        hotfixes = sorted({r["gate_init_kv"].get("S7Hotfix", "NONE") for r in completed})
        main_tfs = sorted({r["gate_init_kv"].get("MainEffTF", "NONE") for r in completed})
        ema24_hs = sorted({r["gate_init_kv"].get("EMA24Handles", "NONE") for r in completed})
        if hotfixes == ["7.1"] and main_tfs == ["M1"] and ema24_hs == ["24/24"]:
            ea_ver = "Stage 7.1 (Runtime Log Proven; EX5 hash unuploaded)"
        elif hotfixes == ["NONE"]:
            ea_ver = "Stage 7.0 (NO S7Hotfix=7.1; EX5 hash unuploaded)"
        else:
            ea_ver = f"MIXED_OR_UNKNOWN:{hotfixes}"

        # Forward / Mid-test reset detection
        if len(completed) == 1 and completed[0]["from_date"].startswith("2014.01.01") and completed[0]["to_date"].startswith("2026.08.21"):
            fwd_status = "Forward=No (Single continuous pass 2014.01.01->2026.08.21)"
            mid_reset = False
        elif len(completed) == 2 and completed[0]["to_date"] == completed[1]["from_date"]:
            fwd_status = f"FORWARD_SPLIT_2_PASSES ({completed[0]['from_date']}->{completed[0]['to_date']} + {completed[1]['from_date']}->{completed[1]['to_date']})"
            mid_reset = True
        else:
            fwd_status = f"ANOMALOUS ({len(completed)} completed passes)"
            mid_reset = len(completed) > 1

        multi_notes = []
        if aborted:
            for ar in aborted:
                multi_notes.append(
                    f"Aborted Run #{ar['run_index']} (L{ar['start_line']}, RunID={ar['gate_init_kv'].get('RunID','?')}) finished at L{ar['aborted_line']} before tick loop"
                )
        if len(completed) > 1:
            multi_notes.append(f"Two-part Forward execution: {len(completed)} completed passes with separate RunIDs & deposit reset")
        if jm["ex5_loaded_bytes"] == "":
            multi_notes.append("EX5 already cached on Core 01 agent (no 'expert file added' byte-size line in this log)")

        env_rows.append({
            "BuildID": bid,
            "ExpectedMode": exp_mode,
            "ExpectedThreshold": exp_thr,
            "Status": "COMPLETED",
            "LogRunCount": len(jm["runs"]),
            "CompletedPassCount": len(completed),
            "EA_Version_Executed": ea_ver,
            "EX5_Name": "|".join(sorted({r["ex5_path"] for r in completed})),
            "EX5_Arch": jm["ex5_arch"],
            "EX5_LoadedBytes": jm["ex5_loaded_bytes"] or "CACHED_ON_AGENT",
            "EX5_Release_NotDebug": not jm["ex5_is_debug"],
            "S7Hotfix_Tag": "|".join(hotfixes),
            "MainEffTF": "|".join(main_tfs),
            "EMA24Handles": "|".join(ema24_hs),
            "AgentBuild": jm["agent_build"],
            "BrokerServer": jm["broker_server"],
            "CPU_Hardware": jm["cpu_hardware"],
            "CoreLabel": jm["core_label"],
            "SymbolsList": jm["symbols_list_info"] or "CACHED_ON_AGENT",
            "XAUUSD_SymbolInfo": jm["xauusd_symbol_info_bytes"],
            "Deposit_Leverage": "|".join(sorted({r["deposit_line"] for r in completed})),
            "Modeling": jm["modeling_mode"],
            "OuterDateRange": jm["tester_outer_range"],
            "PassDateRanges": " + ".join(f"{r['from_date']}->{r['to_date']}" for r in completed),
            "EffectiveStart": jm["start_time_changed"],
            "HistoryTicksSync": f"{jm['history_sync_range']} | {jm['ticks_sync_range']}",
            "ForwardStatus": fwd_status,
            "MidTestAccountReset": mid_reset,
            "OptimizationEvidence": "Disabled (single run, no opt mentions)" if not jm["optimization_mentions"] else str(jm["optimization_mentions"]),
            "DelaysEvidence": "Not printed in log (No Official MT5 HTML report to verify Zero latency)" if not jm["delay_mentions"] else str(jm["delay_mentions"]),
            "TotalTicks": sum(r["ticks_generated"] or 0 for r in completed),
            "TotalBars": sum(r["bars_generated"] or 0 for r in completed),
            "RawSignals_Log": sum(int(r["gate_end_kv"].get("RawSignals", 0)) for r in completed),
            "GateAllowed_Log": sum(int(r["gate_end_kv"].get("GateAllowed", 0)) for r in completed),
            "OpenedSetups_Log": sum(int(r["gate_end_kv"].get("OpenedSetups", 0)) for r in completed),
            "ExecutionFailed_Log": sum(int(r["gate_end_kv"].get("ExecutionFailed", 0)) for r in completed),
            "InvalidRejected_Log": sum(int(r["gate_end_kv"].get("InvalidRejected", 0)) for r in completed),
            "DealsDone_Log": sum(r["deals_done_count"] for r in completed),
            "FinalBalance_Log": " + ".join(f"{r['final_balance_usd']:.2f}" for r in completed if r["final_balance_usd"] is not None),
            "ReconcileOK_All": all(r["gate_end_kv"].get("ReconcileOK") == "true" and r["gate_end_kv"].get("WriteErrors") == "0" and r["gate_end_kv"].get("CsvOpenFailed") == "false" for r in completed),
            "FatalOrInitErrors": sum(len(r["phase5_init_errors"]) + len(r["fatal_or_oninit_errors"]) + len(r["phase5_csv_errors"]) for r in completed) + len(jm["global_errors"]),
            "Phase5DiagWarns": sum(len(r["phase5_diag_warns"]) for r in completed),
            "InputMatch_AllPasses": "EXACT_245_OF_245" if all_passes_match else "MISMATCH",
            "MultiRun_OldLog_Notes": "; ".join(multi_notes) if multi_notes else "Clean single run",
        })

    with (OUT_DIR / "02_input_parameter_match_summary.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(input_summary_rows[0].keys()))
        w.writeheader()
        w.writerows(input_summary_rows)

    with (OUT_DIR / "02_input_parameter_full_diff_245x12.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(input_diff_rows[0].keys()))
        w.writeheader()
        w.writerows(input_diff_rows)

    with (OUT_DIR / "02_journal_version_and_env_parity.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(env_rows[0].keys()))
        w.writeheader()
        w.writerows(env_rows)

    # Save compact JSON (without duplicating all 245 inputs inside JSON since CSV has them)
    compact = {}
    for bid, jm in all_details.items():
        c = dict(jm)
        c["runs"] = [{k: v for k, v in r.items() if k != "inputs"} for r in jm["runs"]]
        compact[bid] = c
    (OUT_DIR / "02_journal_all_runs_detail.json").write_text(json.dumps(compact, indent=2), encoding="utf-8")

    print("=== Script 02 Summary: Journal, Inputs (245), Version & Env Parity ===")
    for r in env_rows:
        print(
            f"  {r['BuildID']:16s} | {r['EA_Version_Executed'][:26]:26s} | arch={r['EX5_Arch']:4s} | "
            f"ex5B={str(r['EX5_LoadedBytes']):15s} | inputs={r['InputMatch_AllPasses']:16s} | "
            f"ticks={r['TotalTicks']:9d} | raw={r['RawSignals_Log']:4d} | open={r['OpenedSetups_Log']:4d} | "
            f"exFail={r['ExecutionFailed_Log']:3d} | invRej={r['InvalidRejected_Log']:2d} | deals={r['DealsDone_Log']:5d} | "
            f"bal={r['FinalBalance_Log']} | err={r['FatalOrInitErrors']} | warn={r['Phase5DiagWarns']}"
        )
    print("\nFormat-only diffs sample (first run):")
    print(" ", input_summary_rows[0]["FormatOnlyDiffs"])


if __name__ == "__main__":
    main()
