#!/usr/bin/env python3
"""
FAM Phase 5.0-Fix1 T02 Comprehensive Independent Audit — Script 01:
Parses PKWARE multi-disk split-ZIP archives for T00 (main/New1) and T02 (main/New2),
extracts all files, verifies CRC32 of every entry, computes SHA-256 of archives & extracted files,
and inventories all artifacts (CSVs, journals, PNG stop screenshots, reports, .set files).
"""
from __future__ import annotations

import csv
import hashlib
import json
import struct
import zlib
from pathlib import Path

ROOT = Path("/home/user/FAM")
PKG = ROOT / "FAM_Phase_5_0_Fix1_T02_Audit"
RES = PKG / "results"
RES.mkdir(parents=True, exist_ok=True)

TMP = Path("/tmp/fam_t02_audit")


def sha256_file(p: Path) -> str:
    h = hashlib.sha256()
    with p.open("rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def extract_split_zip(parts: list[Path], out_dir: Path) -> list[dict]:
    """Extract a PKWARE multi-disk split-ZIP (z01, z02, ..., zip) with exact per-entry CRC32 check."""
    out_dir.mkdir(parents=True, exist_ok=True)
    last = parts[-1].read_bytes()
    eocd_pos = last.rfind(b"PK\x05\x06")
    if eocd_pos < 0:
        raise RuntimeError(f"EOCD signature not found in {parts[-1]}")
    (
        disk_num,
        cd_start_disk,
        _disk_entries,
        total_entries,
        cd_size,
        cd_offset,
        _comment_len,
    ) = struct.unpack_from("<HHHHIIH", last, eocd_pos + 4)

    # Read Central Directory (handles CD spanning disks if ever needed)
    cd_buf = bytearray()
    cur_disk = cd_start_disk
    cur_off = cd_offset
    rem = cd_size
    while rem > 0:
        with parts[cur_disk].open("rb") as f:
            f.seek(cur_off)
            chunk = f.read(rem)
        cd_buf.extend(chunk)
        rem -= len(chunk)
        cur_disk += 1
        cur_off = 0

    def read_across(disk: int, off: int, length: int) -> bytes:
        buf = bytearray()
        d, o, r = disk, off, length
        while r > 0:
            with parts[d].open("rb") as f:
                f.seek(o)
                c = f.read(r)
            if not c:
                raise EOFError(f"Unexpected EOF at disk={d}, off={o}, rem={r}")
            buf.extend(c)
            r -= len(c)
            d += 1
            o = 0
        return bytes(buf)

    manifest = []
    pos = 0
    for idx in range(total_entries):
        if cd_buf[pos : pos + 4] != b"PK\x01\x02":
            raise RuntimeError(f"Bad CD entry signature at entry {idx}")
        (
            _v_made,
            _v_need,
            _flags,
            comp_method,
            _mod_time,
            _mod_date,
            crc_expected,
            comp_size,
            uncomp_size,
            fn_len,
            ex_len,
            cm_len,
            disk_start,
            _int_attr,
            _ext_attr,
            lh_off,
        ) = struct.unpack_from("<HHHHHHIIIHHHHHII", cd_buf, pos + 4)
        fn = cd_buf[pos + 46 : pos + 46 + fn_len].decode("utf-8", errors="replace")
        pos += 46 + fn_len + ex_len + cm_len

        if fn.endswith("/"):
            (out_dir / fn).mkdir(parents=True, exist_ok=True)
            continue

        lh = read_across(disk_start, lh_off, 30)
        if lh[:4] != b"PK\x03\x04":
            raise RuntimeError(f"Bad local header for {fn}")
        l_fn_len, l_ex_len = struct.unpack_from("<HH", lh, 26)
        data_off = lh_off + 30 + l_fn_len + l_ex_len
        # Advance disk if data_off exceeds part size
        d_cur = disk_start
        while data_off >= parts[d_cur].stat().st_size and d_cur + 1 < len(parts):
            data_off -= parts[d_cur].stat().st_size
            d_cur += 1

        raw_comp = read_across(d_cur, data_off, comp_size)
        if comp_method == 0:
            data = raw_comp
        elif comp_method == 8:
            data = zlib.decompress(raw_comp, -15)
        else:
            raise RuntimeError(f"Unsupported compression method {comp_method} for {fn}")

        crc_actual = zlib.crc32(data) & 0xFFFFFFFF
        crc_ok = (crc_actual == crc_expected) and (len(data) == uncomp_size)

        dest = out_dir / fn
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(data)

        manifest.append(
            {
                "entry_name": fn,
                "comp_method": comp_method,
                "comp_size": comp_size,
                "uncomp_size": uncomp_size,
                "crc32_expected": f"{crc_expected:08x}",
                "crc32_actual": f"{crc_actual:08x}",
                "crc32_pass": crc_ok,
                "sha256": hashlib.sha256(data).hexdigest(),
            }
        )
    return manifest


def main() -> None:
    t00_parts = [TMP / "t00_raw" / f for f in ["Files.z01", "Files.z02", "Files.z03", "Files.zip"]]
    t02_parts = [TMP / "t02_raw" / f for f in ["new3.z01", "new3.z02", "new3.zip"]]

    print("[01] Extracting & verifying T00 (New1)...")
    t00_mf = extract_split_zip(t00_parts, TMP / "t00_extracted")
    print("[01] Extracting & verifying T02 (New2)...")
    t02_mf = extract_split_zip(t02_parts, TMP / "t02_extracted")

    for name, mf in [("01_t00_crc32_manifest.csv", t00_mf), ("01_t02_crc32_manifest.csv", t02_mf)]:
        with (RES / name).open("w", encoding="utf-8", newline="") as f:
            w = csv.DictWriter(f, fieldnames=list(mf[0].keys()))
            w.writeheader()
            w.writerows(mf)

    def summarize(label: str, parts: list[Path], mf: list[dict]) -> dict:
        pngs = [r for r in mf if r["entry_name"].lower().endswith(".png")]
        non_png = [r for r in mf if not r["entry_name"].lower().endswith(".png")]
        exts = {}
        for r in mf:
            e = Path(r["entry_name"]).suffix.lower() or "(no_ext)"
            exts[e] = exts.get(e, 0) + 1
        return {
            "label": label,
            "parts": [
                {"name": p.name, "bytes": p.stat().st_size, "sha256": sha256_file(p)}
                for p in parts
            ],
            "total_compressed_bytes": sum(p.stat().st_size for p in parts),
            "total_files": len(mf),
            "crc32_passed": sum(1 for r in mf if r["crc32_pass"]),
            "crc32_failed": sum(1 for r in mf if not r["crc32_pass"]),
            "total_uncompressed_bytes": sum(r["uncomp_size"] for r in mf),
            "png_count": len(pngs),
            "non_png_count": len(non_png),
            "extension_counts": exts,
            "non_png_files": [
                {"entry_name": r["entry_name"], "bytes": r["uncomp_size"], "sha256": r["sha256"]}
                for r in sorted(non_png, key=lambda x: x["entry_name"])
            ],
        }

    summary = {
        "T00_New1": summarize("T00_New1", t00_parts, t00_mf),
        "T02_New2": summarize("T02_New2", t02_parts, t02_mf),
    }
    (RES / "01_archive_inventory_summary.json").write_text(
        json.dumps(summary, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    print(json.dumps({
        "T00": {k: v for k, v in summary["T00_New1"].items() if k != "non_png_files"},
        "T02": {k: v for k, v in summary["T02_New2"].items() if k != "non_png_files"},
    }, indent=2))
    print("\n=== T02 NON-PNG FILES ===")
    for r in summary["T02_New2"]["non_png_files"]:
        print(f"  {r['bytes']:>13,}  {r['entry_name']}")


if __name__ == "__main__":
    main()
