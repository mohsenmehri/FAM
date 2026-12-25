#!/usr/bin/env python3
"""
FAM Phase 5.3 — Script 00:
Independently reload ALL FOUR real MT5 Phase 5.1 backtest runs (T00, T02, T01, T05)
directly from CRC32-verified PKWARE split-ZIP archives on origin/main (New1..New4).

Builds clean, auditable master datasets in /tmp/fam_p53_cache/ with exact real MT5
SignalDT and CloseDT timestamps (from Phase5_SignalGate + SetupLifecycleEvents + RX_Labels),
and reconciles every completed trade count, stop count, and dollar PnL to $0.00 against Phase 5.1.

Strictly Read-Only: zero changes outside FAM_Phase_5_3_Statistical_Repair/ and /tmp/fam_p53_cache/.
"""

from __future__ import annotations

import hashlib
import json
import pathlib
import struct
import subprocess
import zlib
import numpy as np
import pandas as pd

REPO_ROOT = pathlib.Path("/home/user/FAM")
OUT_ROOT = REPO_ROOT / "FAM_Phase_5_3_Statistical_Repair"
RES_DIR = OUT_ROOT / "results"
CACHE_DIR = pathlib.Path("/tmp/fam_p53_cache")
RAW_DIR = CACHE_DIR / "raw"
RES_DIR.mkdir(parents=True, exist_ok=True)
RAW_DIR.mkdir(parents=True, exist_ok=True)

ARCHIVES = {
    "T00": {"folder": "New1", "parts": ["Files.z01", "Files.z02", "Files.z03", "Files.zip"]},
    "T02": {"folder": "New2", "parts": ["new3.z01", "new3.z02", "new3.zip"]},
    "T01": {"folder": "New3", "parts": ["Files.z01", "Files.z02", "Files.zip"]},
    "T05": {"folder": "New4", "parts": ["Files.z01", "Files.z02", "Files.zip"]},
}

EXPECTED_P51 = {
    "T00": {"comp": 6694, "stops": 125, "net": -10669.22},
    "T02": {"comp": 3535, "stops": 45,  "net": 837.96},
    "T01": {"comp": 2151, "stops": 25,  "net": 1446.87},
    "T05": {"comp": 3457, "stops": 43,  "net": -225.03},
}


def extract_split_zip(run_key: str, cfg: dict) -> dict:
    dest = RAW_DIR / run_key
    dest.mkdir(parents=True, exist_ok=True)

    parts_bytes = []
    for pname in cfg["parts"]:
        raw = subprocess.check_output(["git", "show", f"origin/main:{cfg['folder']}/{pname}"], cwd=REPO_ROOT)
        parts_bytes.append(raw)

    disk_offs = [0]
    for p in parts_bytes[:-1]:
        disk_offs.append(disk_offs[-1] + len(p))
    data = b"".join(parts_bytes)

    eocd = data.rfind(b"PK\x05\x06")
    assert eocd != -1, f"EOCD missing for {run_key}"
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
    saved_csv = 0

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
        raw = comp if method == 0 else zlib.decompress(comp, -15)

        calc = zlib.crc32(raw) & 0xFFFFFFFF
        total_files += 1
        if calc == crc32 and len(raw) == uncomp_sz:
            crc_pass += 1

        # Keep largest copy of each non-PNG file (avoids tiny header-only aborted-init duplicates in New1)
        if not fn.lower().endswith(".png"):
            base = pathlib.Path(fn).name
            target = dest / base
            if not target.exists() or len(raw) > target.stat().st_size:
                target.write_bytes(raw)
                saved_csv += 1

    assert crc_pass == total_files, f"CRC32 failure in {run_key}: {crc_pass}/{total_files}"
    return {
        "Run": run_key,
        "Archive_Folder": cfg["folder"],
        "Total_Members": total_files,
        "CRC32_Pass": crc_pass,
        "CRC32_Fail": total_files - crc_pass,
        "Compressed_MB": round(len(data) / (1024 * 1024), 2),
    }


def pick_largest(folder: pathlib.Path, pattern: str) -> pathlib.Path:
    cands = list(folder.glob(pattern))
    assert cands, f"No file matching {pattern} in {folder}"
    return max(cands, key=lambda p: p.stat().st_size)


def parse_dt_series(s: pd.Series) -> pd.Series:
    """Parse MT5 timestamps ('YYYY.MM.DD HH:MM:SS' or ISO) cleanly."""
    s_str = s.astype(str).str.strip().str.replace(".", "-", regex=False)
    return pd.to_datetime(s_str, errors="coerce")


def build_run_master(run_key: str) -> tuple[pd.DataFrame, pd.DataFrame, dict]:
    rdir = RAW_DIR / run_key
    gate_path = pick_largest(rdir, "Phase5_SignalGate_*.csv")
    feat_path = pick_largest(rdir, "RX_*_Features.csv")
    lbl_path = pick_largest(rdir, "RX_*_Labels.csv")
    life_path = pick_largest(rdir, "RX_*_SetupLifecycleEvents.csv")

    gate = pd.read_csv(gate_path, low_memory=False)
    feat = pd.read_csv(feat_path, low_memory=False)
    lbl = pd.read_csv(lbl_path, low_memory=False)
    life = pd.read_csv(life_path, low_memory=False)

    # Parse exact SignalDT from SignalGate
    gate["SignalDT"] = parse_dt_series(gate["SignalTime"])
    gate["Year"] = gate["SignalDT"].dt.year
    gate["YearMonth"] = gate["SignalDT"].dt.strftime("%Y-%m")

    life["EventDT"] = parse_dt_series(life["EventTime"])
    life_close = life.groupby("SetupID", as_index=False).agg(
        Life_OpenDT=("EventDT", "min"),
        Life_CloseDT=("EventDT", "max"),
        Life_EventCount=("EventDT", "count"),
        Life_LastEvent=("EventName", "last"),
    )

    lbl["Lbl_CloseDT"] = parse_dt_series(lbl["CloseTime"])
    lbl["Lbl_Step1FillDT"] = parse_dt_series(lbl["Step1FillTime"])

    opened = gate[gate["ExecutionStatus"] == "OPENED"].copy()
    assert (opened["SetupID"] > 0).all(), f"{run_key}: OPENED rows with SetupID <= 0!"

    # Merge opened Gate + Labels + Features + Lifecycle CloseDT
    m = opened.merge(lbl, on="SetupID", how="left", suffixes=("", "_lbl"))
    m = m.merge(life_close, on="SetupID", how="left")
    feat_keep = [c for c in feat.columns if c not in m.columns or c == "SetupID"]
    m = m.merge(feat[feat_keep], on="SetupID", how="left").copy()

    # Exact CloseDT from RX_Labels.CloseTime (cross-checked vs SetupLifecycleEvents)
    close_dt = m["Lbl_CloseDT"].fillna(m["Life_CloseDT"])
    final_ev = m["FinalEvent"].astype(str).str.strip().str.upper()
    is_comp = (final_ev.isin(["TP", "STOP"]) & (pd.to_numeric(m["IsCensored"], errors="coerce").fillna(0) == 0)).astype(int)
    dur_sec = (close_dt - m["SignalDT"]).dt.total_seconds()
    gann_m15 = pd.to_numeric(m["GannAligned"], errors="coerce").fillna(0).astype(int)

    extra = pd.DataFrame({
        "CloseDT": close_dt,
        "FinalEvent_Clean": final_ev,
        "IsCompleted": is_comp,
        "IsStop": (final_ev == "STOP").astype(int),
        "IsTP": (final_ev == "TP").astype(int),
        "Duration_Sec": dur_sec,
        "Duration_Min": dur_sec / 60.0,
        "Duration_Hours": dur_sec / 3600.0,
        "CloseYear": close_dt.dt.year,
        "CloseYearMonth": close_dt.dt.strftime("%Y-%m"),
        "Gann_M15_Aligned": gann_m15,
    }, index=m.index)
    m = pd.concat([m, extra], axis=1)
    m["FinalProfit"] = pd.to_numeric(m["FinalProfit"], errors="coerce")
    m["MaxStep"] = pd.to_numeric(m["MaxStep"], errors="coerce")

    # Reconcile exact Phase 5.1 numbers to $0.00!
    comp = m[m["IsCompleted"] == 1]
    n_comp = len(comp)
    n_stops = int(comp["IsStop"].sum())
    net_usd = round(float(comp["FinalProfit"].sum()), 2)
    exp = EXPECTED_P51[run_key]
    assert n_comp == exp["comp"], f"{run_key} Comp mismatch: {n_comp} vs {exp['comp']}"
    assert n_stops == exp["stops"], f"{run_key} Stops mismatch: {n_stops} vs {exp['stops']}"
    assert abs(net_usd - exp["net"]) < 0.015, f"{run_key} Net mismatch: {net_usd} vs {exp['net']}"

    # Cross-check CloseTime vs Lifecycle max EventTime
    close_diff_sec = (comp["Lbl_CloseDT"] - comp["Life_CloseDT"]).abs().dt.total_seconds()
    max_close_discrep_sec = float(close_diff_sec.max()) if close_diff_sec.notna().any() else 0.0

    n_close_null = int(comp["CloseDT"].isna().sum())
    n_neg_dur = int((comp["Duration_Sec"] < 0).sum())
    max_dur_h = float(comp["Duration_Hours"].max())
    med_dur_h = float(comp["Duration_Hours"].median())
    p99_dur_h = float(comp["Duration_Hours"].quantile(0.99))

    # Save clean caches
    m.to_pickle(CACHE_DIR / f"master_{run_key}.pkl")
    gate.to_pickle(CACHE_DIR / f"gate_{run_key}.pkl")

    audit = {
        "Run": run_key,
        "Gate_Total_Signals": len(gate),
        "Opened_Setups": len(m),
        "Completed_Setups": n_comp,
        "EOT_Censored": len(m) - n_comp,
        "Completed_Stops": n_stops,
        "Completed_StopRate_Pct": round(100.0 * n_stops / n_comp, 4),
        "Completed_Net_USD": net_usd,
        "PnL_Diff_vs_Phase51_USD": round(net_usd - exp["net"], 4),
        "SignalDT_Missing": int(comp["SignalDT"].isna().sum()),
        "CloseDT_Missing": n_close_null,
        "Negative_Duration_Count": n_neg_dur,
        "Max_Lbl_vs_Life_CloseDiff_Sec": round(max_close_discrep_sec, 1),
        "Duration_Median_Hours": round(med_dur_h, 3),
        "Duration_P99_Hours": round(p99_dur_h, 3),
        "Duration_Max_Hours": round(max_dur_h, 3),
        "CloseDT_Source": "RX_Labels.CloseTime (verified vs Lifecycle)",
    }
    return m, gate, audit


if __name__ == "__main__":
    print("=== FAM Phase 5.3 Script 00: Reloading Real MT5 Phase 5.1 Archives (CRC32 Verified) ===")
    rows = []
    for rk, cfg in ARCHIVES.items():
        z_info = extract_split_zip(rk, cfg)
        _, _, m_info = build_run_master(rk)
        rec = {**z_info, **m_info}
        rows.append(rec)
        print(f"  [{rk}] CRC32={z_info['CRC32_Pass']}/{z_info['Total_Members']} | "
              f"Comp={m_info['Completed_Setups']:,} | Stops={m_info['Completed_Stops']} | "
              f"Net={m_info['Completed_Net_USD']:+,.2f} (diff=${m_info['PnL_Diff_vs_Phase51_USD']:.4f}) | "
              f"CloseDT_miss={m_info['CloseDT_Missing']} | Dur Med/P99/Max={m_info['Duration_Median_Hours']:.2f}h/"
              f"{m_info['Duration_P99_Hours']:.2f}h/{m_info['Duration_Max_Hours']:.2f}h | Src={m_info['CloseDT_Source']}")

    df_a = pd.DataFrame(rows)
    df_a.to_csv(RES_DIR / "01_data_reload_crc32_audit.csv", index=False)
    print(f"\nSaved {RES_DIR / '01_data_reload_crc32_audit.csv'}")
    print("[DONE] Script 00 finished cleanly.")
