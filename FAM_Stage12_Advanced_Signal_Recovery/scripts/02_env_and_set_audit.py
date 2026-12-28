#!/usr/bin/env python3
"""
Stage 12.1 — Task 3 & 4: Environment & SET/parameter audit for all 8 Stage 11 runs.
Streams log headers/metadata directly from the joined zip archives without full extraction.
"""
import csv
import json
import re
import zipfile
from pathlib import Path

RUNS = [
    ("R0", "S11_R0_CONTROL", "1"),
    ("HB5", "S11_HB5_REFERENCE", "13"),
    ("SOFT", "S11_SOFT_REFERENCE", "18"),
    ("B2", "S11_B2", "19"),
    ("C2", "S11_C2", "20"),
    ("B9", "S11_B9", "21"),
    ("D6", "S11_D6", "22"),
    ("D8", "S11_D8", "23"),
]

OUT_CSV = Path("FAM_Stage12_Advanced_Signal_Recovery/results/02_backtest_environment_and_set_audit.csv")
OUT_CSV.parent.mkdir(parents=True, exist_ok=True)


def audit_run(run_id, expected_tag, expected_mode):
    zpath = Path(f"/tmp/fam_s12_work/{run_id}_full.zip")
    with zipfile.ZipFile(zpath) as z:
        names = z.namelist()
        log_name = next((n for n in names if n.endswith(".log")), "")
        manifest_name = next((n for n in names if n.endswith("Manifest.json")), "")
        sg_name = next((n for n in names if "Phase5_SignalGate" in n), "")
        stop_pngs = [n for n in names if n.lower().endswith(".png") and "StopScreenshots" in n]

        manifest = {}
        if manifest_name:
            with z.open(manifest_name) as f:
                manifest = json.loads(f.read().decode("utf-8", errors="replace"))

        inp_mode = ""
        inp_tag = ""
        set_param_lines = 0
        ea_line = ""
        period_line = ""
        if log_name:
            with z.open(log_name) as f:
                raw = f.read(2 * 1024 * 1024)
            is_utf16 = raw[:2] == b"\xff\xfe" or raw[1:2] == b"\x00"
            text = raw.decode("utf-16-le" if is_utf16 else "utf-8", errors="replace")
            for line in text.splitlines():
                if not inp_mode and "inp_p5_filter_mode=" in line:
                    m = re.search(r"inp_p5_filter_mode=(\d+)", line)
                    if m:
                        inp_mode = m.group(1)
                if not inp_tag and "inp_p5_run_tag=" in line:
                    m = re.search(r"inp_p5_run_tag=([^\s\r\n]+)", line)
                    if m:
                        inp_tag = m.group(1)
                if "inp_" in line and "=" in line:
                    set_param_lines += 1
                if not ea_line and "FAM" in line and ".ex5" in line.lower():
                    ea_line = line.strip()[:120]
                if not period_line and "2014.01.01" in line:
                    period_line = line.strip()[:120]

        # Extract run tag & filter mode from SignalGate filename / first data row as fallback
        sg_rows = 0
        sg_mode = ""
        sg_tag = ""
        if sg_name:
            with z.open(sg_name) as f:
                reader = csv.DictReader((l.decode("utf-8-sig", errors="replace") for l in f))
                for i, row in enumerate(reader):
                    if i == 0:
                        sg_mode = row.get("FilterMode", row.get("filter_mode", ""))
                        sg_tag = row.get("RunTag", row.get("run_tag", ""))
                    sg_rows += 1

        return {
            "run_id": run_id,
            "expected_tag": expected_tag,
            "expected_mode": expected_mode,
            "log_file": log_name,
            "log_inp_mode": inp_mode,
            "log_inp_tag": inp_tag,
            "sg_file": sg_name,
            "sg_rows": sg_rows,
            "sg_mode": sg_mode,
            "sg_tag": sg_tag,
            "manifest_symbol": manifest.get("symbol", manifest.get("Symbol", "")),
            "manifest_timeframe": manifest.get("timeframe", manifest.get("Timeframe", "")),
            "manifest_run_id": manifest.get("run_id", manifest.get("RunID", "")),
            "log_inp_lines_in_head2mb": set_param_lines,
            "stop_screenshot_count": len(stop_pngs),
            "total_zip_entries": len(names),
            "mode_match": (inp_mode == expected_mode) or (sg_mode == expected_mode),
            "tag_match": (inp_tag == expected_tag) or (sg_tag == expected_tag) or (expected_tag in sg_name),
        }


def main():
    rows = []
    for run_id, tag, mode in RUNS:
        r = audit_run(run_id, tag, mode)
        rows.append(r)
        print(
            f"{run_id:5s} | mode={r['log_inp_mode'] or r['sg_mode']:>2s} (exp {mode:>2s}) "
            f"| tag={r['log_inp_tag'] or r['sg_tag'] or r['sg_file']:<22s} "
            f"| sg_rows={r['sg_rows']} | pngs={r['stop_screenshot_count']:2d} | ok={r['mode_match'] and r['tag_match']}"
        )

    with OUT_CSV.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        w.writeheader()
        w.writerows(rows)
    print(f"Wrote {len(rows)} rows to {OUT_CSV}")


if __name__ == "__main__":
    main()
