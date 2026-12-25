#!/usr/bin/env python3
"""
FAM Phase 5.0-Fix1 T01_RSI_30 (New3) Independent Adversarial Audit — Script 01:
Exact PKWARE Split-ZIP extraction & CRC32 + SHA-256 verification for:
- New3 (T01_RSI_30, 3 parts: Files.z01, Files.z02, Files.zip)
- New2 (T02_RSI_50, 3 parts: new3.z01, new3.z02, new3.zip)
- New1 (T00_Baseline, 4 parts: Files.z01..Files.zip)
"""
from __future__ import annotations

import csv
import hashlib
import json
import struct
import zlib
from pathlib import Path

ROOT = Path("/home/user/FAM")
OUT = ROOT / "FAM_Phase_5_0_Fix1_T01_Audit" / "results"
OUT.mkdir(parents=True, exist_ok=True)
WORK = Path("/tmp/fam_t01_audit")


def sha256_file(p: Path) -> str:
    h = hashlib.sha256()
    with p.open("rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def extract_split_zip(parts: list[Path], out_dir: Path) -> tuple[list[dict], dict]:
    out_dir.mkdir(parents=True, exist_ok=True)
    part_info = []
    part_sizes = []
    for p in parts:
        sz = p.stat().st_size
        part_sizes.append(sz)
        part_info.append({"part": p.name, "bytes": sz, "sha256": sha256_file(p)})

    # Read EOCD from final part
    last_data = parts[-1].read_bytes()
    eocd_sig = b"PK\x05\x06"
    eocd_pos = last_data.rfind(eocd_sig)
    assert eocd_pos != -1, f"EOCD not found in {parts[-1]}"
    disk_num, cd_start_disk, entries_disk, total_entries, cd_size, cd_offset, comment_len = struct.unpack_from(
        "<HHHHIIH", last_data, eocd_pos + 4
    )

    # Check ZIP64 EOCD locator
    if total_entries == 0xFFFF or cd_size == 0xFFFFFFFF or cd_offset == 0xFFFFFFFF or disk_num == 0xFFFF:
        loc_sig = b"PK\x06\x07"
        loc_pos = last_data.rfind(loc_sig, 0, eocd_pos)
        assert loc_pos != -1, "ZIP64 locator missing"
        z64_disk, z64_off, _ = struct.unpack_from("<IQI", last_data, loc_pos + 4)
        with parts[z64_disk].open("rb") as f:
            f.seek(z64_off)
            z64 = f.read(56)
        assert z64[:4] == b"PK\x06\x06"
        _, _, _, disk_num, cd_start_disk, entries_disk, total_entries, cd_size, cd_offset = struct.unpack_from(
            "<QHHIIQQQQ", z64, 4
        )

    def read_span(start_disk: int, start_off: int, length: int) -> bytes:
        rem = length
        d = start_disk
        off = start_off
        chunks = []
        while rem > 0:
            with parts[d].open("rb") as f:
                f.seek(off)
                chunk = f.read(rem)
            if not chunk:
                d += 1
                off = 0
                continue
            chunks.append(chunk)
            rem -= len(chunk)
            if rem > 0:
                d += 1
                off = 0
        return b"".join(chunks)

    cd_bytes = read_span(cd_start_disk, cd_offset, cd_size)
    pos = 0
    rows = []
    n_pass = 0
    n_fail = 0
    for _ in range(total_entries):
        assert cd_bytes[pos:pos + 4] == b"PK\x01\x02", f"Bad CD sig at {pos}"
        (
            _vmade, _vneed, flags, method, _mtime, _mdate,
            crc_exp, comp_sz, uncomp_sz, fn_len, ex_len, cm_len,
            disk_start, _iattr, _eattr, lfh_off,
        ) = struct.unpack_from("<HHHHHHIIIHHHHHII", cd_bytes, pos + 4)
        fn = cd_bytes[pos + 46:pos + 46 + fn_len].decode("utf-8", errors="replace")
        extra = cd_bytes[pos + 46 + fn_len:pos + 46 + fn_len + ex_len]
        pos += 46 + fn_len + ex_len + cm_len

        # Parse ZIP64 extra field if needed
        ep = 0
        while ep + 4 <= len(extra):
            hid, hlen = struct.unpack_from("<HH", extra, ep)
            if hid == 0x0001:
                zp = ep + 4
                if uncomp_sz == 0xFFFFFFFF:
                    (uncomp_sz,) = struct.unpack_from("<Q", extra, zp); zp += 8
                if comp_sz == 0xFFFFFFFF:
                    (comp_sz,) = struct.unpack_from("<Q", extra, zp); zp += 8
                if lfh_off == 0xFFFFFFFF:
                    (lfh_off,) = struct.unpack_from("<Q", extra, zp); zp += 8
                if disk_start == 0xFFFF:
                    (disk_start,) = struct.unpack_from("<I", extra, zp); zp += 4
            ep += 4 + hlen

        if fn.endswith("/"):
            (out_dir / fn).mkdir(parents=True, exist_ok=True)
            continue

        lfh = read_span(disk_start, lfh_off, 30)
        assert lfh[:4] == b"PK\x03\x04", f"Bad LFH for {fn}"
        l_fn_len, l_ex_len = struct.unpack_from("<HH", lfh, 26)
        data_off = lfh_off + 30 + l_fn_len + l_ex_len
        d_cur = disk_start
        while data_off >= part_sizes[d_cur]:
            data_off -= part_sizes[d_cur]
            d_cur += 1

        comp_data = read_span(d_cur, data_off, comp_sz)
        if method == 0:
            raw = comp_data
        elif method == 8:
            raw = zlib.decompress(comp_data, -zlib.MAX_WBITS)
        else:
            raise ValueError(f"Unsupported ZIP method {method} for {fn}")

        crc_act = zlib.crc32(raw) & 0xFFFFFFFF
        ok = (crc_act == crc_exp) and (len(raw) == uncomp_sz)
        if ok:
            n_pass += 1
        else:
            n_fail += 1

        dest = out_dir / fn
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(raw)

        rows.append({
            "archive_path": fn,
            "method": method,
            "compressed_bytes": comp_sz,
            "uncompressed_bytes": uncomp_sz,
            "expected_crc32": f"{crc_exp:08x}",
            "actual_crc32": f"{crc_act:08x}",
            "crc32_pass": ok,
            "sha256": hashlib.sha256(raw).hexdigest(),
        })

    summary = {
        "parts": part_info,
        "total_archive_bytes": sum(part_sizes),
        "total_files": len(rows),
        "crc32_pass_count": n_pass,
        "crc32_fail_count": n_fail,
        "total_uncompressed_bytes": sum(r["uncompressed_bytes"] for r in rows),
        "png_files": sum(1 for r in rows if r["archive_path"].lower().endswith(".png")),
        "non_png_files": [r["archive_path"] for r in rows if not r["archive_path"].lower().endswith(".png")],
        "has_mt5_html_or_xml_report": any(r["archive_path"].lower().endswith((".htm", ".html", ".xml")) and "quality" not in r["archive_path"].lower() for r in rows),
        "has_set_file": any(r["archive_path"].lower().endswith(".set") for r in rows),
        "has_ex5_binary": any(r["archive_path"].lower().endswith(".ex5") for r in rows),
    }
    return rows, summary


def main() -> None:
    specs = [
        ("T01_New3", [WORK / "t01_raw" / f for f in ("Files.z01", "Files.z02", "Files.zip")], WORK / "t01_extracted", "01_t01_crc32_manifest.csv"),
        ("T02_New2", [WORK / "t02_raw" / f for f in ("new3.z01", "new3.z02", "new3.zip")], WORK / "t02_extracted", "01_t02_crc32_manifest.csv"),
        ("T00_New1", [WORK / "t00_raw" / f for f in ("Files.z01", "Files.z02", "Files.z03", "Files.zip")], WORK / "t00_extracted", "01_t00_crc32_manifest.csv"),
    ]
    all_sum = {}
    for tag, parts, dst, mf_name in specs:
        print(f"[01] Extracting & verifying {tag}...")
        rows, s = extract_split_zip(parts, dst)
        all_sum[tag] = s
        with (OUT / mf_name).open("w", encoding="utf-8", newline="") as f:
            w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
            w.writeheader()
            w.writerows(rows)
        print(
            f"  -> {tag}: {s['crc32_pass_count']}/{s['total_files']} CRC32 PASS "
            f"(FAIL={s['crc32_fail_count']}), Archive={s['total_archive_bytes']/1e6:.2f} MB, "
            f"Extracted={s['total_uncompressed_bytes']/1e6:.2f} MB, PNGs={s['png_files']}"
        )

    (OUT / "01_archive_inventory_summary.json").write_text(json.dumps(all_sum, indent=2), encoding="utf-8")
    print("\n=== T01 (New3) Non-PNG Extracted Files ===")
    for fn in sorted(all_sum["T01_New3"]["non_png_files"]):
        print(" ", fn)


if __name__ == "__main__":
    main()
