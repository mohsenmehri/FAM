#!/usr/bin/env python3
"""
FAM Phase 5.0-Fix1 T00 Baseline Audit — Script 01:
1. Reassembles and verifies SHA-256 of all 4 split-ZIP parts (Files.z01..Files.zip) for:
   - Target run:  New1 (FAM_Research_5_0_Fix1 T00 Baseline)
   - Reference:   New  (Phase 4 Baseline FAM_Research_3_6B_fix2_PNG)
2. Parses PKWARE Split-ZIP Central Directory & Local Headers cleanly, extracts every member,
   and independently computes CRC32 + exact uncompressed byte size for 100% of files.
3. Audits all extracted non-PNG files, aborted header-only duplicate files, and StopScreenshots PNGs
   (including exact overlap and SHA-256 comparison against Phase 4's 105 PNGs).

Outputs:
  - FAM_Phase_5_0_Fix1_T00_Audit/results/01_new1_crc32_manifest.csv
  - FAM_Phase_5_0_Fix1_T00_Audit/results/01_ref_crc32_manifest.csv
  - FAM_Phase_5_0_Fix1_T00_Audit/results/01_png_screenshots_comparison.csv
  - FAM_Phase_5_0_Fix1_T00_Audit/results/01_archive_inventory_summary.json
"""
from __future__ import annotations

import csv
import hashlib
import json
import re
import struct
import subprocess
import zlib
from pathlib import Path

ROOT = Path("/home/user/FAM")
WORK = Path("/tmp/fam_t00_audit")
RES = ROOT / "FAM_Phase_5_0_Fix1_T00_Audit" / "results"
RES.mkdir(parents=True, exist_ok=True)

PARTS = ["Files.z01", "Files.z02", "Files.z03", "Files.zip"]


def sha256_file(p: Path) -> str:
    h = hashlib.sha256()
    with p.open("rb") as f:
        for chunk in iter(lambda: f.read(4 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def ensure_raw_parts(git_folder: str, raw_dir: Path) -> list[dict]:
    raw_dir.mkdir(parents=True, exist_ok=True)
    out = []
    for fn in PARTS:
        p = raw_dir / fn
        if not p.exists() or p.stat().st_size == 0:
            data = subprocess.check_output(["git", "show", f"origin/main:{git_folder}/{fn}"], cwd=ROOT)
            p.write_bytes(data)
        out.append({
            "part": fn,
            "bytes": p.stat().st_size,
            "sha256": sha256_file(p),
        })
    return out


def extract_and_verify_split_zip(raw_dir: Path, out_dir: Path) -> list[dict]:
    out_dir.mkdir(parents=True, exist_ok=True)
    part_paths = [raw_dir / fn for fn in PARTS]
    sizes = [p.stat().st_size for p in part_paths]
    offsets = []
    acc = 0
    for s in sizes:
        offsets.append(acc)
        acc += s

    stream_path = raw_dir.parent / f"{raw_dir.name}_stream_verify.bin"
    with stream_path.open("wb") as wf:
        for p in part_paths:
            with p.open("rb") as rf:
                while True:
                    b = rf.read(4 << 20)
                    if not b:
                        break
                    wf.write(b)

    data_size = stream_path.stat().st_size
    assert data_size == acc

    manifest = []
    with stream_path.open("rb") as f:
        tail_start = max(0, data_size - 65557)
        f.seek(tail_start)
        tail = f.read()
        eocd_pos = tail.rfind(b"PK\x05\x06")
        assert eocd_pos >= 0
        eocd = tail[eocd_pos:]
        sig, disk_no, cd_disk, n_disk, n_total, cd_size, cd_off, _ = struct.unpack("<4sHHHHIIH", eocd[:22])
        assert sig == b"PK\x05\x06"
        f.seek(offsets[cd_disk] + cd_off)
        cd = f.read(cd_size)
        pos = 0
        for _ in range(n_total):
            assert cd[pos:pos + 4] == b"PK\x01\x02"
            (
                _, _, _, method, _, _, crc_exp, comp_sz, uncomp_sz,
                fn_len, ex_len, cm_len, disk_start, _, _, rel_off,
            ) = struct.unpack("<HHHHHHIIIHHHHHII", cd[pos + 4:pos + 46])
            pos += 46
            fn = cd[pos:pos + fn_len].decode("utf-8", errors="replace")
            extra = cd[pos + fn_len:pos + fn_len + ex_len]
            pos += fn_len + ex_len + cm_len

            if uncomp_sz == 0xFFFFFFFF or comp_sz == 0xFFFFFFFF or rel_off == 0xFFFFFFFF or disk_start == 0xFFFF:
                ep = 0
                while ep + 4 <= len(extra):
                    hid, hsz = struct.unpack("<HH", extra[ep:ep + 4])
                    ep += 4
                    edata = extra[ep:ep + hsz]
                    ep += hsz
                    if hid == 0x0001:
                        qp = 0
                        if uncomp_sz == 0xFFFFFFFF:
                            uncomp_sz = struct.unpack("<Q", edata[qp:qp + 8])[0]; qp += 8
                        if comp_sz == 0xFFFFFFFF:
                            comp_sz = struct.unpack("<Q", edata[qp:qp + 8])[0]; qp += 8
                        if rel_off == 0xFFFFFFFF:
                            rel_off = struct.unpack("<Q", edata[qp:qp + 8])[0]; qp += 8
                        if disk_start == 0xFFFF:
                            disk_start = struct.unpack("<I", edata[qp:qp + 4])[0]; qp += 4

            if fn.endswith("/"):
                (out_dir / fn).mkdir(parents=True, exist_ok=True)
                continue

            abs_lh = offsets[disk_start] + rel_off
            f.seek(abs_lh)
            lh = f.read(30)
            assert lh[:4] == b"PK\x03\x04"
            _, _, _, _, _, _, _, _, _, lh_fn_len, lh_ex_len = struct.unpack("<4sHHHHHIIIHH", lh)
            f.seek(abs_lh + 30 + lh_fn_len + lh_ex_len)

            out_p = out_dir / fn
            out_p.parent.mkdir(parents=True, exist_ok=True)

            crc_calc = 0
            written = 0
            h_sha = hashlib.sha256()
            if method == 0:
                rem = comp_sz
                with out_p.open("wb") as wf:
                    while rem > 0:
                        buf = f.read(min(rem, 4 << 20))
                        wf.write(buf)
                        crc_calc = zlib.crc32(buf, crc_calc)
                        h_sha.update(buf)
                        written += len(buf)
                        rem -= len(buf)
            elif method == 8:
                dec = zlib.decompressobj(-15)
                rem = comp_sz
                with out_p.open("wb") as wf:
                    while rem > 0:
                        cbuf = f.read(min(rem, 4 << 20))
                        rem -= len(cbuf)
                        dbuf = dec.decompress(cbuf)
                        wf.write(dbuf)
                        crc_calc = zlib.crc32(dbuf, crc_calc)
                        h_sha.update(dbuf)
                        written += len(dbuf)
                    tail_d = dec.flush()
                    if tail_d:
                        wf.write(tail_d)
                        crc_calc = zlib.crc32(tail_d, crc_calc)
                        h_sha.update(tail_d)
                        written += len(tail_d)
            else:
                raise RuntimeError(f"Unsupported method {method}")

            crc_calc &= 0xFFFFFFFF
            ok = (crc_calc == crc_exp) and (written == uncomp_sz)
            assert ok, f"CRC/size fail on {fn}"
            manifest.append({
                "filename": fn,
                "disk_start": disk_start,
                "method": method,
                "compressed_size": comp_sz,
                "uncompressed_size": uncomp_sz,
                "crc32_expected": f"{crc_exp:08x}",
                "crc32_actual": f"{crc_calc:08x}",
                "crc32_pass": True,
                "sha256": h_sha.hexdigest(),
            })

    stream_path.unlink()
    return sorted(manifest, key=lambda x: x["filename"])


def parse_png_name(fn: str) -> dict:
    # Example: Files/StopScreenshots/LONG/STOP_SIG_XAUUSD_M1_SIG20140507_150400_S147_BUY_MINOR_ACCOUNT_STOP_0002.png
    m = re.search(r"StopScreenshots/(LONG|SHORT)/STOP_SIG_XAUUSD_M1_SIG(\d{8})_(\d{6})_S(\d+)_(BUY|SELL)_([^_]+)_ACCOUNT_STOP_(\d+)\.png$", fn)
    if not m:
        return {"parsed": False, "filename": fn}
    return {
        "parsed": True,
        "subfolder": m.group(1),
        "sig_date": f"{m.group(2)[:4]}.{m.group(2)[4:6]}.{m.group(2)[6:8]}",
        "sig_time": f"{m.group(3)[:2]}:{m.group(3)[2:4]}:{m.group(3)[4:6]}",
        "setup_id": int(m.group(4)),
        "side": m.group(5),
        "scale": m.group(6),
        "stop_seq": int(m.group(7)),
    }


def main() -> None:
    new1_parts = ensure_raw_parts("New1", WORK / "new1_raw")
    ref_parts = ensure_raw_parts("New", WORK / "ref_raw")

    new1_man = extract_and_verify_split_zip(WORK / "new1_raw", WORK / "new1_extracted")
    ref_man = extract_and_verify_split_zip(WORK / "ref_raw", WORK / "ref_extracted")

    for name, man in [("01_new1_crc32_manifest.csv", new1_man), ("01_ref_crc32_manifest.csv", ref_man)]:
        with (RES / name).open("w", encoding="utf-8", newline="") as f:
            w = csv.DictWriter(f, fieldnames=list(man[0].keys()))
            w.writeheader()
            w.writerows(man)

    # Compare StopScreenshots PNGs
    new1_pngs = {m["filename"]: m for m in new1_man if m["filename"].lower().endswith(".png")}
    ref_pngs = {m["filename"]: m for m in ref_man if m["filename"].lower().endswith(".png")}

    all_png_names = sorted(set(new1_pngs) | set(ref_pngs))
    png_rows = []
    exact_name_match = 0
    exact_sha_match = 0
    only_new1 = []
    only_ref = []
    for fn in all_png_names:
        in_new1 = fn in new1_pngs
        in_ref = fn in ref_pngs
        info = parse_png_name(fn)
        sha_eq = (in_new1 and in_ref and new1_pngs[fn]["sha256"] == ref_pngs[fn]["sha256"])
        if in_new1 and in_ref:
            exact_name_match += 1
            if sha_eq:
                exact_sha_match += 1
        elif in_new1:
            only_new1.append(info)
        else:
            only_ref.append(info)
        png_rows.append({
            "filename": fn,
            "setup_id": info.get("setup_id", ""),
            "sig_date": info.get("sig_date", ""),
            "sig_time": info.get("sig_time", ""),
            "side": info.get("side", ""),
            "stop_seq": info.get("stop_seq", ""),
            "in_ref": in_ref,
            "in_new1": in_new1,
            "ref_bytes": ref_pngs[fn]["uncompressed_size"] if in_ref else "",
            "new1_bytes": new1_pngs[fn]["uncompressed_size"] if in_new1 else "",
            "sha256_identical": sha_eq,
        })

    with (RES / "01_png_screenshots_comparison.csv").open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(png_rows[0].keys()))
        w.writeheader()
        w.writerows(png_rows)

    # Identify aborted Run 1 header-only files in New1
    non_png_new1 = [m for m in new1_man if not m["filename"].lower().endswith(".png")]
    aborted_run1_files = [m["filename"] for m in non_png_new1 if m["uncompressed_size"] < 500 and any(k in m["filename"] for k in ["_7709", "_7471", "_5299", "_6448", "_7205", "_7948"])]

    # Check if MT5 HTML/XML/XLSX report or .set file is present in New1
    has_mt5_report = any(m["filename"].lower().endswith((".htm", ".xml", ".xlsx")) and "DatasetQualityReport" not in m["filename"] for m in new1_man)
    has_set_file = any(m["filename"].lower().endswith(".set") for m in new1_man)

    summary = {
        "new1_parts": new1_parts,
        "new1_total_compressed_parts_bytes": sum(x["bytes"] for x in new1_parts),
        "new1_files_count": len(new1_man),
        "new1_crc32_passed": sum(1 for x in new1_man if x["crc32_pass"]),
        "new1_total_uncompressed_bytes": sum(x["uncompressed_size"] for x in new1_man),
        "new1_non_png_count": len(non_png_new1),
        "new1_png_count": len(new1_pngs),
        "new1_aborted_run1_header_only_files": aborted_run1_files,
        "new1_contains_mt5_tester_report_htm_xml": has_mt5_report,
        "new1_contains_set_file": has_set_file,
        "ref_parts": ref_parts,
        "ref_files_count": len(ref_man),
        "ref_crc32_passed": sum(1 for x in ref_man if x["crc32_pass"]),
        "ref_total_uncompressed_bytes": sum(x["uncompressed_size"] for x in ref_man),
        "ref_png_count": len(ref_pngs),
        "png_comparison": {
            "ref_count": len(ref_pngs),
            "new1_count": len(new1_pngs),
            "exact_filename_overlap": exact_name_match,
            "exact_sha256_identical_overlap": exact_sha_match,
            "only_in_ref_count": len(only_ref),
            "only_in_new1_count": len(only_new1),
            "only_in_new1_min_date": min(x["sig_date"] for x in only_new1) if only_new1 else None,
            "only_in_new1_max_date": max(x["sig_date"] for x in only_new1) if only_new1 else None,
            "only_in_new1_min_setup_id": min(x["setup_id"] for x in only_new1) if only_new1 else None,
            "only_in_new1_max_setup_id": max(x["setup_id"] for x in only_new1) if only_new1 else None,
        },
    }
    (RES / "01_archive_inventory_summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
