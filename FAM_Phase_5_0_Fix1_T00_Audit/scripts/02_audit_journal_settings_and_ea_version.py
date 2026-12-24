#!/usr/bin/env python3
"""
FAM Phase 5.0-Fix1 T00 Baseline Audit — Script 02:
Forensic audit of MT5 Strategy Tester journals:
  - Target:    New1/Files/20261224.log (3.63M lines, UTF-16LE)
  - Reference: New/Files/20261223.log  (3.43M lines, UTF-16LE)
  - Spec:      FAM_Research_5_0_Fix1/sets/T00_Baseline.set

Checks:
  1. EA version/binary identity, Run 1 (aborted) vs Run 2 (full), tester environment (broker, symbol,
     TF, modeling, date range, deposit, leverage, build, history sync).
  2. Exact 220/220 base inputs diff (New1 Run2 vs Phase 4 Ref) and 227/227 diff vs T00_Baseline.set.
  3. Line-by-line trade/deal/order/account-stop journal stream comparison up to 2026.02.02 09:31:00
     to find the EXACT FIRST journal divergence down to the second, ticket, price, and volume.
  4. Full verbatim Setup 6341 timeline comparison around 2026.02.02 09:13 -> exit.

Outputs:
  - FAM_Phase_5_0_Fix1_T00_Audit/results/02_journal_and_settings_audit.json
  - FAM_Phase_5_0_Fix1_T00_Audit/results/02_inputs_comparison_227.csv
  - FAM_Phase_5_0_Fix1_T00_Audit/results/02_setup6341_divergence_timeline.txt
"""
from __future__ import annotations

import csv
import json
import re
from pathlib import Path

ROOT = Path("/home/user/FAM")
NEW1_LOG = Path("/tmp/fam_t00_audit/new1_extracted/Files/20261224.log")
REF_LOG = Path("/tmp/fam_t00_audit/ref_extracted/Files/20261223.log")
T00_SET = ROOT / "FAM_Research_5_0_Fix1" / "sets" / "T00_Baseline.set"
RES = ROOT / "FAM_Phase_5_0_Fix1_T00_Audit" / "results"


def parse_set_file(p: Path) -> dict[str, str]:
    out = {}
    raw = p.read_bytes()
    txt = raw.decode("utf-16") if raw[:2] in (b"\xff\xfe", b"\xfe\xff") else raw.decode("utf-8-sig")
    for ln in txt.splitlines():
        s = ln.strip()
        if not s or s.startswith(";"):
            continue
        if "=" in s:
            k, v = s.split("=", 1)
            v = v.split("||")[0].strip()
            out[k.strip()] = v
    return out


def parse_log_meta_and_inputs(p: Path) -> dict:
    runs = []
    cur = None
    in_inputs = False
    with p.open("r", encoding="utf-16", errors="replace") as f:
        for lno, ln in enumerate(f, 1):
            parts = ln.rstrip("\r\n").split("\t")
            msg = parts[4] if len(parts) >= 5 else ln.rstrip("\r\n")
            if "expert file added:" in msg:
                cur = {"start_line": lno, "expert_line": msg, "meta": {}, "inputs": {}, "p5_init": None, "p5_end": None, "final_balance": None, "stop_out_lines": [], "profile_d": None, "r33_end": None, "rx_done": None, "ticks_line": None}
                runs.append(cur)
                in_inputs = False
                continue
            if cur is None:
                continue
            if "initial deposit " in msg:
                cur["meta"]["deposit_leverage"] = msg
            elif "agent build" in msg or "login (build" in msg:
                cur["meta"]["build"] = msg
            elif "history synchronized from" in msg:
                cur["meta"]["history_sync"] = msg
            elif "history ticks synchronized from" in msg:
                cur["meta"]["ticks_sync"] = msg
            elif "generating based on" in msg:
                cur["meta"]["modeling"] = msg
            elif "started with inputs:" in msg:
                cur["meta"]["testing_range"] = msg
                in_inputs = True
                continue
            elif in_inputs:
                if msg.startswith("  ") and "=" in msg and not msg.strip().startswith("="):
                    k, v = msg.strip().split("=", 1)
                    cur["inputs"][k.strip()] = v.strip()
                elif msg.startswith("  ="):
                    continue
                else:
                    in_inputs = False

            if "PHASE5_GATE_INIT|" in msg:
                cur["p5_init"] = msg
            elif "PHASE5_GATE_END|" in msg:
                cur["p5_end"] = msg
            elif "final balance " in msg:
                cur["final_balance"] = msg
            elif "stop out" in msg.lower():
                cur["stop_out_lines"].append((lno, msg))
            elif "PROFILE_STATS|Profile=D_FULL|" in msg:
                cur["profile_d"] = msg
            elif "R33_END|" in msg:
                cur["r33_end"] = msg
            elif "RX|EXPORT_DONE|" in msg:
                cur["rx_done"] = msg
            elif "ticks," in msg and "bars generated" in msg:
                cur["ticks_line"] = msg
    return {"file": p.name, "bytes": p.stat().st_size, "runs": runs}


def normalize_val(v: str) -> str:
    try:
        fv = float(v)
        return f"{fv:.8f}"
    except Exception:
        return v.strip().lower()


def extract_trade_events(p: Path, start_line: int, cutoff_dt: str = "2026.02.02 09:31:00") -> tuple[list[tuple[int, str, str]], list[tuple[int, str]]]:
    """
    Extract normalized MT5 Core execution events (timestamp, normalized_event) from start_line
    up through cutoff_dt, plus verbatim lines for Setup 6341 window (2026.02.02 09:12..14:00).
    """
    events = []
    s6341 = []
    # Match lines starting with YYYY.MM.DD HH:MM:SS   ...
    dt_re = re.compile(r"^(\d{4}\.\d{2}\.\d{2} \d{2}:\d{2}:\d{2})\s+(.*)$")
    # Capture actual broker trade executions, deals, TP hits, stops, rejections
    trade_prefixes = (
        "market buy ", "market sell ", "buy limit ", "sell limit ",
        "instant buy ", "instant sell ", "order #", "deal #",
        "take profit triggered ", "stop loss triggered ", "position stop out ",
        "failed ", "ACCOUNT_STOP", "DOLLAR_STOP", "STOP_CLOSE", "CTrade::",
        "order canceled ", "order expired ", "position modified ",
    )
    with p.open("r", encoding="utf-16", errors="replace") as f:
        for lno, ln in enumerate(f, 1):
            if lno < start_line:
                continue
            parts = ln.rstrip("\r\n").split("\t")
            if len(parts) < 5:
                continue
            msg = parts[4]
            m = dt_re.match(msg)
            if not m:
                continue
            dt, body = m.group(1), m.group(2)
            if "2026.02.02 09:12:00" <= dt <= "2026.02.02 15:00:00":
                s6341.append((lno, msg))
            if dt > cutoff_dt:
                break
            if body.startswith(trade_prefixes) or "ACCOUNT_STOP" in body or "stop out" in body.lower():
                events.append((lno, dt, body))
    return events, s6341


def main() -> None:
    new1_meta = parse_log_meta_and_inputs(NEW1_LOG)
    ref_meta = parse_log_meta_and_inputs(REF_LOG)
    t00_set = parse_set_file(T00_SET)

    assert len(new1_meta["runs"]) == 2, f"Expected 2 runs in 20261224.log, got {len(new1_meta['runs'])}"
    assert len(ref_meta["runs"]) == 1, f"Expected 1 run in 20261223.log, got {len(ref_meta['runs'])}"

    run1 = new1_meta["runs"][0]
    run2 = new1_meta["runs"][1]
    ref_run = ref_meta["runs"][0]

    # Compare inputs
    all_keys = sorted(set(ref_run["inputs"]) | set(run2["inputs"]) | set(t00_set))
    inp_rows = []
    base_diff = []
    t00_diff = []
    for k in all_keys:
        v_ref = ref_run["inputs"].get(k, "<ABSENT>")
        v_new1 = run2["inputs"].get(k, "<ABSENT>")
        v_set = t00_set.get(k, "<ABSENT>")
        is_p5 = k.startswith("inp_p5_")
        eq_ref = (v_ref != "<ABSENT>" and v_new1 != "<ABSENT>" and normalize_val(v_ref) == normalize_val(v_new1))
        eq_set = (v_set != "<ABSENT>" and v_new1 != "<ABSENT>" and normalize_val(v_set) == normalize_val(v_new1))
        if not is_p5 and not eq_ref:
            base_diff.append({"key": k, "ref": v_ref, "new1": v_new1})
        if not eq_set:
            t00_diff.append({"key": k, "t00_set": v_set, "new1": v_new1})
        inp_rows.append({
            "parameter": k,
            "category": "Phase5_Fix1" if is_p5 else "Base_3_6B",
            "ref_20261223": v_ref,
            "new1_20261224_run2": v_new1,
            "t00_baseline_set": v_set,
            "matches_ref": eq_ref if not is_p5 else "N/A_P5",
            "matches_t00_set": eq_set,
        })

    with (RES / "02_inputs_comparison_227.csv").open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(inp_rows[0].keys()))
        w.writeheader()
        w.writerows(inp_rows)

    # Stream-compare ALL trade execution events in the MT5 journal up to 2026.02.02 09:31:00!
    print("[02] Comparing full MT5 journal trade execution streams up to 2026.02.02 09:31:00...")
    ev_ref, s6341_ref = extract_trade_events(REF_LOG, ref_run["start_line"], "2026.02.02 09:31:00")
    ev_new1, s6341_new1 = extract_trade_events(NEW1_LOG, run2["start_line"], "2026.02.02 09:31:00")

    first_diff = None
    matched_prefix = 0
    for idx in range(min(len(ev_ref), len(ev_new1))):
        r_lno, r_dt, r_body = ev_ref[idx]
        n_lno, n_dt, n_body = ev_new1[idx]
        if r_dt == n_dt and r_body == n_body:
            matched_prefix += 1
        else:
            first_diff = {
                "event_index": idx,
                "ref_line": r_lno,
                "ref_dt": r_dt,
                "ref_body": r_body,
                "new1_line": n_lno,
                "new1_dt": n_dt,
                "new1_body": n_body,
            }
            break

    # Save verbatim Setup 6341 divergence timeline
    tl_lines = [
        "=== PHASE 4 REFERENCE (20261223.log, $10,000) — Setup 6341 Window (2026.02.02 09:12..15:00) ===",
        *[f"L{lno}: {m}" for lno, m in s6341_ref[:150]],
        "",
        "=== NEW1 T00 FIX1 (20261224.log Run 2, $100,000) — Setup 6341 Window (2026.02.02 09:12..15:00) ===",
        *[f"L{lno}: {m}" for lno, m in s6341_new1[:200]],
    ]
    (RES / "02_setup6341_divergence_timeline.txt").write_text("\n".join(tl_lines), encoding="utf-8")

    # Strip huge inputs dict from summary JSON (saved in CSV)
    def slim_run(r: dict) -> dict:
        d = {k: v for k, v in r.items() if k != "inputs"}
        d["input_count"] = len(r["inputs"])
        return d

    summary = {
        "new1_run1_aborted": slim_run(run1),
        "new1_run2_full": slim_run(run2),
        "ref_run": slim_run(ref_run),
        "inputs_audit": {
            "ref_base_count": len(ref_run["inputs"]),
            "new1_run2_total_count": len(run2["inputs"]),
            "t00_set_total_count": len(t00_set),
            "base_inputs_diff_count": len(base_diff),
            "base_inputs_diffs": base_diff,
            "t00_set_diff_count": len(t00_diff),
            "t00_set_diffs": t00_diff,
            "p5_inputs_in_new1_run2": {k: run2["inputs"][k] for k in sorted(run2["inputs"]) if k.startswith("inp_p5_")},
        },
        "journal_trade_event_stream_audit_to_2026_02_02_09_31": {
            "ref_trade_events_count": len(ev_ref),
            "new1_trade_events_count": len(ev_new1),
            "exact_byte_identical_prefix_events": matched_prefix,
            "first_journal_divergence": first_diff,
            "last_matched_event_before_divergence": {
                "event_index": matched_prefix - 1,
                "ref": ev_ref[matched_prefix - 1],
                "new1": ev_new1[matched_prefix - 1],
            } if matched_prefix > 0 else None,
        },
    }
    (RES / "02_journal_and_settings_audit.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
