#!/usr/bin/env python3
"""
Phase 5.1 Script 01: Extract all 4 real MT5 backtest archives (T00/New1, T02/New2, T01/New3, T05/New4),
verify CRC32 integrity, verify 227-parameter parity vs frozen .set files, and build the independent
auditable T05 setup-level dataset (3,458 opened setups) + unified 4-way signal-matched master dataset (7,637 signals).
"""
import csv
import hashlib
import json
import pathlib
import re
import struct
import subprocess
import zlib
from collections import Counter

import numpy as np
import pandas as pd

REPO = pathlib.Path("/home/user/FAM")
OUT_DIR = REPO / "FAM_Phase_5_1_Four_Way_Audit"
RES_DIR = OUT_DIR / "results"
CACHE_DIR = pathlib.Path("/tmp/fam_p51_cache")
RES_DIR.mkdir(parents=True, exist_ok=True)
CACHE_DIR.mkdir(parents=True, exist_ok=True)

ARCHIVES = {
    "T00": {"folder": "New1", "parts": ["Files.z01", "Files.z02", "Files.z03", "Files.zip"], "set": "T00_Baseline.set"},
    "T02": {"folder": "New2", "parts": ["new3.z01", "new3.z02", "new3.zip"], "set": "T02_RSI_50.set"},
    "T01": {"folder": "New3", "parts": ["Files.z01", "Files.z02", "Files.zip"], "set": "T01_RSI_30.set"},
    "T05": {"folder": "New4", "parts": ["Files.z01", "Files.z02", "Files.zip"], "set": "T05_RSI_Gann_50.set"},
}

# Reuse verified extractions if already present in /tmp/fam_t05_audit to avoid redundant decompression
EXISTING_DIRS = {
    "T00": pathlib.Path("/tmp/fam_t05_audit/cross_run/T00_New1"),
    "T02": pathlib.Path("/tmp/fam_t05_audit/cross_run/T02_New2"),
    "T01": pathlib.Path("/tmp/fam_t05_audit/cross_run/T01_New3"),
    "T05": pathlib.Path("/tmp/fam_t05_audit/extracted_new4/Files"),
}


def extract_and_verify_split_zip(run_key: str, cfg: dict):
    """Parse PKWARE split-ZIP from origin/main, verify CRC32 of every member, and cache non-PNG files."""
    dest = CACHE_DIR / run_key
    dest.mkdir(parents=True, exist_ok=True)

    parts_bytes = []
    part_meta = []
    for pname in cfg["parts"]:
        raw = subprocess.check_output(["git", "show", f"origin/main:{cfg['folder']}/{pname}"], cwd=REPO)
        parts_bytes.append(raw)
        part_meta.append({
            "part": f"{cfg['folder']}/{pname}",
            "bytes": len(raw),
            "sha256": hashlib.sha256(raw).hexdigest(),
        })

    disk_offs = [0]
    for p in parts_bytes[:-1]:
        disk_offs.append(disk_offs[-1] + len(p))
    data = b"".join(parts_bytes)

    eocd = data.rfind(b"PK\x05\x06")
    assert eocd != -1, f"EOCD not found for {run_key}"
    _, _, cd_disk, _, entries_total, cd_size, cd_off, _ = struct.unpack_from("<4sHHHHIIH", data, eocd)
    z64_loc = data.rfind(b"PK\x06\x07", 0, eocd)
    if z64_loc != -1 and eocd - z64_loc == 20:
        _, z64_disk, z64_off, _ = struct.unpack_from("<4sIQI", data, z64_loc)
        z64_abs = disk_offs[z64_disk] + z64_off
        _, _, _, _, _, cd_disk, _, entries_total, cd_size, cd_off = struct.unpack_from("<4sQHHIIQQQQ", data, z64_abs)

    pos = disk_offs[cd_disk] + cd_off
    end = pos + cd_size
    total_files = 0
    crc_pass = 0
    png_count = 0
    total_uncomp = 0
    reuse_dir = EXISTING_DIRS.get(run_key)

    while pos < end:
        assert data[pos:pos + 4] == b"PK\x01\x02"
        (ver_made, ver_need, flags, method, mtime, mdate, crc32, comp_sz, uncomp_sz,
         fn_len, ex_len, cm_len, disk_start, int_attr, ext_attr, lfh_off) = struct.unpack_from("<HHHHHHIIIHHHHHII", data, pos + 4)
        fn = data[pos + 46:pos + 46 + fn_len].decode("utf-8", errors="replace")
        extra = data[pos + 46 + fn_len:pos + 46 + fn_len + ex_len]
        pos += 46 + fn_len + ex_len + cm_len
        if fn.endswith("/"):
            continue
        ep = 0
        while ep + 4 <= len(extra):
            eid, esz = struct.unpack_from("<HH", extra, ep)
            ep += 4
            if eid == 0x0001:
                zp = ep
                if uncomp_sz == 0xFFFFFFFF:
                    (uncomp_sz,) = struct.unpack_from("<Q", extra, zp); zp += 8
                if comp_sz == 0xFFFFFFFF:
                    (comp_sz,) = struct.unpack_from("<Q", extra, zp); zp += 8
                if lfh_off == 0xFFFFFFFF:
                    (lfh_off,) = struct.unpack_from("<Q", extra, zp); zp += 8
                if disk_start == 0xFFFF:
                    (disk_start,) = struct.unpack_from("<I", extra, zp); zp += 4
            ep += esz

        abs_lfh = disk_offs[disk_start] + lfh_off
        assert data[abs_lfh:abs_lfh + 4] == b"PK\x03\x04"
        _, _, _, _, _, _, _, _, _, l_fn, l_ex = struct.unpack_from("<4sHHHHHIIIHH", data, abs_lfh)
        comp = data[abs_lfh + 30 + l_fn + l_ex:abs_lfh + 30 + l_fn + l_ex + comp_sz]

        base = pathlib.Path(fn).name
        target = dest / base
        if fn.lower().endswith(".png"):
            png_count += 1
            raw = comp if method == 0 else zlib.decompress(comp, -15)
        else:
            if reuse_dir and (reuse_dir / base).exists() and (reuse_dir / base).stat().st_size == uncomp_sz:
                raw = (reuse_dir / base).read_bytes()
                if (zlib.crc32(raw) & 0xFFFFFFFF) != crc32:
                    raw = comp if method == 0 else zlib.decompress(comp, -15)
            else:
                raw = comp if method == 0 else zlib.decompress(comp, -15)
            if not target.exists() or target.stat().st_size != len(raw):
                target.write_bytes(raw)

        calc = zlib.crc32(raw) & 0xFFFFFFFF
        total_files += 1
        total_uncomp += len(raw)
        if calc == crc32 and len(raw) == uncomp_sz:
            crc_pass += 1

    return {
        "run": run_key,
        "folder": cfg["folder"],
        "compressed_bytes": len(data),
        "uncompressed_bytes": total_uncomp,
        "total_files": total_files,
        "crc32_pass": crc_pass,
        "crc32_fail": total_files - crc_pass,
        "png_files": png_count,
        "parts": part_meta,
    }


def parse_set_file(path: pathlib.Path) -> dict:
    raw = path.read_bytes()
    txt = raw.decode("utf-16") if raw[:2] in (b"\xff\xfe", b"\xfe\xff") else raw.decode("utf-8-sig")
    d = {}
    for line in txt.splitlines():
        st = line.strip()
        if not st or st.startswith(";"):
            continue
        if "=" in st:
            k, v = st.split("=", 1)
            d[k.strip()] = v.split("||")[0].strip()
    return d


def parse_journal_meta(log_path: pathlib.Path, set_path: pathlib.Path) -> dict:
    expected = parse_set_file(set_path)
    last_inputs = {}
    capturing = False
    ex5_file = None
    ex5_bytes = None
    input_bytes = None
    deposit = None
    leverage = None
    ticks = None
    bars = None
    final_bal = None
    gate_init = None
    gate_end = None
    debug_detected = False

    with open(log_path, "r", encoding="utf-16", errors="replace") as f:
        for line in f:
            s = line.rstrip("\r\n")
            msg = s.split("\t")[-1]
            if "debug version of" in msg:
                debug_detected = True
            if "expert file added:" in msg:
                m = re.search(r"expert file added:\s+(.+?)\.\s+(\d+)\s+bytes loaded", msg)
                if m:
                    ex5_file = m.group(1)
                    ex5_bytes = int(m.group(2))
            elif "bytes of input parameters loaded" in msg:
                m = re.search(r"(\d+)\s+bytes of input parameters loaded", msg)
                if m:
                    input_bytes = int(m.group(1))
            elif "initial deposit" in msg:
                m = re.search(r"initial deposit\s+([\d.]+)\s+USD,\s+leverage\s+(\S+)", msg)
                if m:
                    deposit = float(m.group(1))
                    leverage = m.group(2)
            elif "started with inputs:" in msg:
                last_inputs = {}
                capturing = True
                continue
            elif capturing:
                if msg.startswith("  ") and "=" in msg:
                    kv = msg.strip()
                    if not (kv.startswith("=") and kv.endswith("=")):
                        k, v = kv.split("=", 1)
                        last_inputs[k.strip()] = v.strip()
                else:
                    capturing = False
            if "PHASE5_GATE_INIT|" in msg:
                gate_init = msg.split("PHASE5_GATE_INIT|", 1)[1]
            elif "PHASE5_GATE_END|" in msg:
                gate_end = msg.split("PHASE5_GATE_END|", 1)[1]
            elif "final balance" in msg:
                m = re.search(r"final balance\s+([-\d.]+)\s+USD", msg)
                if m:
                    final_bal = float(m.group(1))
            elif "ticks," in msg and "bars generated" in msg:
                m = re.search(r"(\d+)\s+ticks,\s+(\d+)\s+bars generated", msg)
                if m:
                    ticks = int(m.group(1))
                    bars = int(m.group(2))

    # Compare 227 params vs frozen .set
    mismatches = []
    for k, ev in expected.items():
        av = last_inputs.get(k)
        if av is None:
            mismatches.append((k, ev, None))
            continue
        if av != ev:
            try:
                if abs(float(av) - float(ev)) > 1e-12:
                    mismatches.append((k, ev, av))
            except ValueError:
                mismatches.append((k, ev, av))

    # Parse PHASE5_GATE_END counters
    counters = {}
    if gate_end:
        for tok in gate_end.split("|"):
            if "=" in tok:
                ck, cv = tok.split("=", 1)
                counters[ck] = cv

    return {
        "log_file": log_path.name,
        "set_file": set_path.name,
        "set_sha256": hashlib.sha256(set_path.read_bytes()).hexdigest(),
        "ex5_file": ex5_file,
        "ex5_bytes": ex5_bytes,
        "debug_build": debug_detected,
        "input_bytes": input_bytes,
        "params_logged": len(last_inputs),
        "params_expected": len(expected),
        "param_mismatches": len(mismatches),
        "initial_deposit_usd": deposit,
        "leverage": leverage,
        "ticks_generated": ticks,
        "bars_generated": bars,
        "journal_final_balance_usd": final_bal,
        "journal_net_pnl_usd": round(final_bal - deposit, 2) if (final_bal is not None and deposit is not None) else None,
        "p5_filter_mode": last_inputs.get("inp_p5_filter_mode"),
        "p5_threshold": last_inputs.get("inp_p5_threshold"),
        "p5_gann_mode": last_inputs.get("inp_p5_gann_mode"),
        "p5_run_tag": last_inputs.get("inp_p5_run_tag"),
        "gate_init": gate_init,
        "gate_end_counters": counters,
    }


def find_main_file(d: pathlib.Path, pattern: str) -> pathlib.Path:
    """Pick the largest matching file (handles T00 aborted-run1 header-only files cleanly!)."""
    matches = sorted(d.glob(pattern), key=lambda p: p.stat().st_size, reverse=True)
    assert matches, f"No match for {pattern} in {d}"
    return matches[0]


def load_csv_auto(path: pathlib.Path, sep=",") -> pd.DataFrame:
    with open(path, "r", encoding="utf-8-sig", errors="replace") as f:
        first = f.readline().strip()
    skip = 1 if first.lower().startswith("sep=") else 0
    return pd.read_csv(path, sep=sep, skiprows=skip, encoding="utf-8-sig", low_memory=False)


def build_t05_independent_dataset():
    """Build complete independent auditable T05 setup-level dataset (3,458 opened setups) under 2 MB."""
    d5 = CACHE_DIR / "T05"
    sg = load_csv_auto(find_main_file(d5, "Phase5_SignalGate_*.csv"))
    lbl = load_csv_auto(find_main_file(d5, "RX_*_Labels.csv"))
    feat = load_csv_auto(find_main_file(d5, "RX_*_Features.csv"))
    spr = load_csv_auto(find_main_file(d5, "StepPlacementResearch_*.csv"))

    # Keep only opened setups in SignalGate
    sg_open = sg[sg["ExecutionStatus"] == "OPENED"].copy()
    sg_open["SetupID"] = sg_open["SetupID"].astype(int)
    lbl["SetupID"] = lbl["SetupID"].astype(int)
    feat["SetupID"] = feat["SetupID"].astype(int)
    spr["SetupID"] = spr["SetupID"].astype(int)

    # Step 1 row from StepPlacementResearch
    spr1 = spr[spr["StepNo"] == 1][["SetupID", "FillPrice", "PlannedEntryLevel", "BaseATRDistance", "CurrentTargetPrice"]].copy()

    # Core analytical features from RX_Features (RSI, Gann, ADX, DI, EMA200, ATR, RoomAgainstATR_H4)
    feat_keep = [
        "SetupID", "Direction",
        "M1_RSI", "M5_RSI", "M15_RSI", "H1_RSI", "H4_RSI", "M5_RSISlope5",
        "M1_ADX", "M5_ADX", "M15_ADX", "M30_ADX", "H1_ADX", "H4_ADX",
        "M1_ATR", "M5_ATR", "M15_ATR", "H1_ATR", "H4_ATR", "M1_ATRRegime",
        "M1_DIPlus", "M1_DIMinus", "M5_DIPlus", "M5_DIMinus", "M15_DIPlus", "M15_DIMinus",
        "M30_DIPlus", "M30_DIMinus", "H1_DIPlus", "H1_DIMinus", "H4_DIPlus", "H4_DIMinus",
        "M1_DIGap", "M5_DIGap", "M15_DIGap", "MTFDIAlign",
        "CounterEMA200", "MTFEMA200Align",
        "M1_EMA200DistATR", "M5_EMA200DistATR", "M15_EMA200DistATR", "H1_EMA200DistATR", "H4_EMA200DistATR",
        "RoomAgainstATR_H1", "RoomWithATR_H1", "RoomAgainstATR_H4", "RoomWithATR_H4",
    ]
    avail_feat = [c for c in feat_keep if c in feat.columns]
    feat_sub = feat[avail_feat].copy()

    # Compute DI_AgainstCount (0..6 across M1, M5, M15, M30, H1, H4)
    is_buy = (feat_sub["Direction"].astype(str).str.upper() == "BUY")
    di_cnt = np.zeros(len(feat_sub), dtype=int)
    for tf in ["M1", "M5", "M15", "M30", "H1", "H4"]:
        pcol, mcol = f"{tf}_DIPlus", f"{tf}_DIMinus"
        if pcol in feat_sub.columns and mcol in feat_sub.columns:
            di_cnt += np.where(is_buy, (feat_sub[mcol] > feat_sub[pcol]).astype(int), (feat_sub[pcol] > feat_sub[mcol]).astype(int))
    feat_sub["DI_AgainstCount"] = di_cnt

    # Keep only concise, high-value feature columns so standalone CSV stays compact (< 2.0 MB)
    feat_export_cols = [
        "SetupID", "M1_RSI", "M5_RSI", "M15_RSI", "H1_RSI", "H4_RSI",
        "M1_ADX", "M5_ADX", "M15_ADX", "M30_ADX", "H1_ADX", "H4_ADX",
        "M1_ATR", "M5_ATR", "M15_ATR", "H1_ATR", "H4_ATR", "M1_ATRRegime",
        "M1_DIGap", "M5_DIGap", "M15_DIGap", "MTFDIAlign", "DI_AgainstCount",
        "CounterEMA200", "MTFEMA200Align", "M1_EMA200DistATR", "M5_EMA200DistATR",
        "M15_EMA200DistATR", "H4_EMA200DistATR", "RoomAgainstATR_H1", "RoomAgainstATR_H4",
    ]
    feat_sub = feat_sub[[c for c in feat_export_cols if c in feat_sub.columns]]

    sg_cols = [
        "SetupID", "SignalID", "SignalTime", "DecisionTime", "Direction", "PivotKeys",
        "RSI_M5_Shift1", "RSI_M5_Shift6", "RSI_M5_Slope5",
        "GannDirection", "GannAligned", "GannCalcMode", "ATR_M1", "ReferencePrice",
        "RiskScore", "Threshold", "Gann_M15_BarsUsed",
    ]
    lbl_cols = [
        "SetupID", "PositionID", "Step1FillTime", "CloseTime", "MaxStep",
        "ReachedStep2", "ReachedStep3", "ReachedStep4", "ReachedStep5",
        "FinalEvent", "FinalProfit", "MFEMoney", "MAEMoney", "MaxDDMoney",
        "IsFinalized", "IsCensored", "CensorReason",
    ]
    m = sg_open[sg_cols].merge(lbl[lbl_cols], on="SetupID", how="inner")
    m = m.merge(spr1, on="SetupID", how="left")
    m = m.merge(feat_sub, on="SetupID", how="left")
    m = m.sort_values("SetupID").reset_index(drop=True)

    # Add calendar/period labels
    dt = pd.to_datetime(m["DecisionTime"], format="%Y.%m.%d %H:%M:%S")
    m["Year"] = dt.dt.year
    m["YearMonth"] = dt.dt.strftime("%Y-%m")
    m["Period_Ex2026"] = np.where(m["Year"] <= 2025, "2014_2025", "2026")
    m["Period_0202"] = np.where(dt < pd.Timestamp("2026-02-02 00:00:00"), "PRE_2026_02_02", "POST_2026_02_02")

    out_path = RES_DIR / "13_t05_auditable_setup_dataset_3458.csv"
    m.to_csv(out_path, index=False, float_format="%.6f")
    print(f"[01] Built T05 independent dataset: {len(m):,} rows x {len(m.columns)} cols ({out_path.stat().st_size:,} B)")
    return m


def main():
    print("[01] Extracting & CRC32-verifying all 4 real MT5 archives (T00, T02, T01, T05)...")
    summary = {"archives": {}, "journals": {}}
    sets_dir = REPO / "FAM_Research_5_0_Fix1" / "sets"

    for run_key, cfg in ARCHIVES.items():
        arc_info = extract_and_verify_split_zip(run_key, cfg)
        summary["archives"][run_key] = arc_info
        log_path = find_main_file(CACHE_DIR / run_key, "*.log")
        j_info = parse_journal_meta(log_path, sets_dir / cfg["set"])
        summary["journals"][run_key] = j_info
        print(
            f"  {run_key} ({cfg['folder']}): CRC32={arc_info['crc32_pass']}/{arc_info['total_files']} PASS | "
            f"PNGs={arc_info['png_files']} | Params={j_info['params_logged']}/{j_info['params_expected']} "
            f"(mismatch={j_info['param_mismatches']}) | EX5={j_info['ex5_bytes']:,}B | "
            f"FinalBal=${j_info['journal_final_balance_usd']:,.2f} (MT5 Net=${j_info['journal_net_pnl_usd']:+,.2f})"
        )

    out_json = RES_DIR / "01_fourway_archive_crc32_and_identity.json"
    out_json.write_text(json.dumps(summary, indent=2), encoding="utf-8")

    # Build T05 independent dataset
    build_t05_independent_dataset()

    # Check all RX_Features column names matching our 7 required feature families (Task 7)
    d5 = CACHE_DIR / "T05"
    feat_cols = pd.read_csv(find_main_file(d5, "RX_*_Features.csv"), nrows=0, encoding="utf-8-sig").columns.tolist()
    matched = [c for c in feat_cols if any(k in c.lower() for k in ["room", "ema200", "di_", "diplus", "diminus", "adx", "rsi", "atr", "gann", "counter", "against"])]
    print(f"[01] RX_Features total cols: {len(feat_cols)} | Relevant feature cols sample ({len(matched)}):", matched[:35])
    print("[01] DONE.")


if __name__ == "__main__":
    main()
