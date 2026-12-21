#!/usr/bin/env python3
"""
Deterministic pure-Python ZIP64 multi-volume extractor for `main@316d0ac:File2`.

Standard `zipfile` fails on spanned archives and Info-ZIP `zip -s 0` corrupts
>4 GB ZIP64 archives. This utility reads the ZIP64 End-of-Central-Directory
directly across `Files.z01`..`Files.z05` + `Files.zip` (either from a directory
or straight from a git commit via `git show`), extracts every member, and
verifies 100% of CRC-32 checksums and byte sizes.
"""
from __future__ import annotations

import argparse
import io
import os
import struct
import subprocess
import sys
import zlib
from pathlib import Path
from typing import List, Tuple

VOLUMES = ("Files.z01", "Files.z02", "Files.z03", "Files.z04", "Files.z05", "Files.zip")


class SpannedReader:
    def __init__(self, paths: List[Path]) -> None:
        self.paths = paths
        self.sizes = [p.stat().st_size for p in paths]
        self.offsets: List[int] = []
        cur = 0
        for sz in self.sizes:
            self.offsets.append(cur)
            cur += sz
        self.total_size = cur
        self.fhs = [open(p, "rb") for p in paths]

    def close(self) -> None:
        for fh in self.fhs:
            fh.close()

    def disk_offset(self, disk_idx: int, local_off: int) -> int:
        return self.offsets[disk_idx] + local_off

    def read_at(self, global_off: int, length: int) -> bytes:
        out = bytearray()
        rem = length
        pos = global_off
        while rem > 0:
            disk = len(self.offsets) - 1
            for i in range(len(self.offsets) - 1):
                if pos < self.offsets[i + 1]:
                    disk = i
                    break
            local_off = pos - self.offsets[disk]
            avail = self.sizes[disk] - local_off
            take = min(rem, avail)
            self.fhs[disk].seek(local_off)
            chunk = self.fhs[disk].read(take)
            if len(chunk) != take:
                raise IOError(f"Short read on disk {disk} at {local_off}")
            out.extend(chunk)
            pos += take
            rem -= take
        return bytes(out)

    def stream_at(self, global_off: int, length: int, chunk_size: int = 1 << 20):
        rem = length
        pos = global_off
        while rem > 0:
            take = min(rem, chunk_size)
            yield self.read_at(pos, take)
            pos += take
            rem -= take


def materialize_from_git(repo: Path, commit: str, subdir: str, stage_dir: Path) -> List[Path]:
    stage_dir.mkdir(parents=True, exist_ok=True)
    out_paths: List[Path] = []
    for vol in VOLUMES:
        dst = stage_dir / vol
        if not dst.exists():
            spec = f"{commit}:{subdir}/{vol}"
            with open(dst, "wb") as f:
                subprocess.run(
                    ["git", "-C", str(repo), "show", spec],
                    stdout=f,
                    check=True,
                )
        out_paths.append(dst)
    return out_paths


def extract_zip64_spanned(volume_paths: List[Path], out_dir: Path) -> Tuple[int, int]:
    out_dir.mkdir(parents=True, exist_ok=True)
    sr = SpannedReader(volume_paths)
    try:
        tail_size = min(sr.total_size, 65557)
        tail = sr.read_at(sr.total_size - tail_size, tail_size)
        eocd_pos = tail.rfind(b"PK\x05\x06")
        if eocd_pos < 0:
            raise ValueError("EOCD signature not found")
        eocd_global = sr.total_size - tail_size + eocd_pos

        loc_pos = tail.rfind(b"PK\x06\x07", 0, eocd_pos)
        if loc_pos >= 0:
            loc = tail[loc_pos : loc_pos + 20]
            _, z64_disk, z64_off, _ = struct.unpack("<4sIQI", loc)
            z64_global = sr.disk_offset(z64_disk, z64_off)
            z64_hdr = sr.read_at(z64_global, 56)
            if z64_hdr[:4] != b"PK\x06\x06":
                raise ValueError("Invalid ZIP64 EOCD signature")
            (_, _, _, _, _, cd_disk, _, total_entries, cd_size, cd_off) = struct.unpack(
                "<4sQHHIIQQQQ", z64_hdr
            )
            cd_global = sr.disk_offset(cd_disk, cd_off)
        else:
            (_, _, cd_disk, _, total_entries, cd_size, cd_off, _) = struct.unpack(
                "<4sHHHHIIH", sr.read_at(eocd_global, 22)
            )
            cd_global = sr.disk_offset(cd_disk, cd_off)

        cd_bytes = sr.read_at(cd_global, cd_size)
        p = 0
        extracted_files = 0
        total_bytes = 0
        for _ in range(total_entries):
            if cd_bytes[p : p + 4] != b"PK\x01\x02":
                raise ValueError(f"Bad central directory entry at offset {p}")
            (
                _, _, _, _, method, _, _, crc_exp, comp_sz, uncomp_sz,
                name_len, extra_len, comm_len, disk_start, _, _, lfh_off
            ) = struct.unpack("<4sHHHHHHIIIHHHHHII", cd_bytes[p : p + 46])
            name = cd_bytes[p + 46 : p + 46 + name_len].decode("utf-8", errors="replace")
            extra = cd_bytes[p + 46 + name_len : p + 46 + name_len + extra_len]
            p += 46 + name_len + extra_len + comm_len

            ep = 0
            while ep + 4 <= len(extra):
                eid, esz = struct.unpack("<HH", extra[ep : ep + 4])
                edata = extra[ep + 4 : ep + 4 + esz]
                ep += 4 + esz
                if eid == 0x0001:
                    off = 0
                    if uncomp_sz == 0xFFFFFFFF:
                        (uncomp_sz,) = struct.unpack("<Q", edata[off : off + 8])
                        off += 8
                    if comp_sz == 0xFFFFFFFF:
                        (comp_sz,) = struct.unpack("<Q", edata[off : off + 8])
                        off += 8
                    if lfh_off == 0xFFFFFFFF:
                        (lfh_off,) = struct.unpack("<Q", edata[off : off + 8])
                        off += 8
                    if disk_start == 0xFFFF:
                        (disk_start,) = struct.unpack("<I", edata[off : off + 4])
                        off += 4

            target = (out_dir / name).resolve()
            if not str(target).startswith(str(out_dir.resolve())):
                raise ValueError(f"Path traversal blocked: {name}")
            if name.endswith("/"):
                target.mkdir(parents=True, exist_ok=True)
                continue

            target.parent.mkdir(parents=True, exist_ok=True)
            lfh_global = sr.disk_offset(disk_start, lfh_off)
            lfh = sr.read_at(lfh_global, 30)
            if lfh[:4] != b"PK\x03\x04":
                raise ValueError(f"Bad local file header for {name}")
            _, _, _, _, _, _, _, _, _, l_name_len, l_extra_len = struct.unpack("<4sHHHHHIIIHH", lfh)
            data_global = lfh_global + 30 + l_name_len + l_extra_len

            crc_got = 0
            written = 0
            with open(target, "wb") as out_f:
                if method == 0:
                    for chunk in sr.stream_at(data_global, comp_sz):
                        out_f.write(chunk)
                        crc_got = zlib.crc32(chunk, crc_got)
                        written += len(chunk)
                elif method == 8:
                    decomp = zlib.decompressobj(-zlib.MAX_WBITS)
                    for chunk in sr.stream_at(data_global, comp_sz):
                        raw = decomp.decompress(chunk)
                        if raw:
                            out_f.write(raw)
                            crc_got = zlib.crc32(raw, crc_got)
                            written += len(raw)
                    tail_raw = decomp.flush()
                    if tail_raw:
                        out_f.write(tail_raw)
                        crc_got = zlib.crc32(tail_raw, crc_got)
                        written += len(tail_raw)
                else:
                    raise NotImplementedError(f"Unsupported compression method {method} for {name}")

            if (crc_got & 0xFFFFFFFF) != crc_exp or written != uncomp_sz:
                raise ValueError(
                    f"Integrity check failed for {name}: "
                    f"CRC {crc_got & 0xFFFFFFFF:#x}!={crc_exp:#x}, size {written}!={uncomp_sz}"
                )
            extracted_files += 1
            total_bytes += written
        return extracted_files, total_bytes
    finally:
        sr.close()


def main() -> int:
    ap = argparse.ArgumentParser(description="Extract main@316d0ac:File2 ZIP64 archive with 100% CRC-32 verification.")
    ap.add_argument("--repo", type=Path, default=Path("/home/user/FAM"))
    ap.add_argument("--commit", type=str, default="316d0ac")
    ap.add_argument("--subdir", type=str, default="File2")
    ap.add_argument("--stage-dir", type=Path, default=Path("/tmp/fam_file2_vols"))
    ap.add_argument("--out-dir", type=Path, default=Path("/tmp/fam_file2"))
    args = ap.parse_args()

    vols = materialize_from_git(args.repo, args.commit, args.subdir, args.stage_dir)
    n_files, n_bytes = extract_zip64_spanned(vols, args.out_dir)
    print(f"OK: extracted {n_files} files ({n_bytes:,} bytes), 100% CRC-32 verified -> {args.out_dir}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
