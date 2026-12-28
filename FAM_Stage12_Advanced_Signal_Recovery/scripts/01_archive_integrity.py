#!/usr/bin/env python3
"""
Stage 12.1 — Task 1: Archive integrity verification (SHA-256, CRC32, size).
Scans all 8 Stage 11 backtest folders in Div/NewTest/ (using S11_D6! for D6).
"""
import csv
import hashlib
import os
import zlib
from pathlib import Path

RUNS = [
    ("R0", "Div/NewTest/S11_R0_CONTROL"),
    ("HB5", "Div/NewTest/S11_HB5_REFERENCE"),
    ("SOFT", "Div/NewTest/S11_SOFT_REFERENCE"),
    ("B2", "Div/NewTest/S11_B2"),
    ("C2", "Div/NewTest/S11_C2"),
    ("B9", "Div/NewTest/S11_B9"),
    ("D6", "Div/NewTest/S11_D6!"),
    ("D8", "Div/NewTest/S11_D8"),
]

OUT_CSV = Path("FAM_Stage12_Advanced_Signal_Recovery/results/01_archive_integrity.csv")
OUT_CSV.parent.mkdir(parents=True, exist_ok=True)


def hash_file(path: Path, chunk_size: int = 4 * 1024 * 1024):
    sha = hashlib.sha256()
    crc = 0
    size = 0
    with path.open("rb") as f:
        while True:
            chunk = f.read(chunk_size)
            if not chunk:
                break
            sha.update(chunk)
            crc = zlib.crc32(chunk, crc)
            size += len(chunk)
    return size, f"{crc & 0xFFFFFFFF:08x}", sha.hexdigest()


def main():
    rows = []
    for run_id, folder in RUNS:
        p = Path(folder)
        if not p.exists():
            raise FileNotFoundError(f"Missing folder: {folder}")
        parts = sorted(x for x in p.iterdir() if x.is_file())
        for part in parts:
            size, crc32_hex, sha256_hex = hash_file(part)
            rows.append({
                "run_id": run_id,
                "folder": folder,
                "filename": part.name,
                "size_bytes": size,
                "crc32": crc32_hex,
                "sha256": sha256_hex,
            })
            print(f"{run_id:5s} | {part.name:12s} | {size:10d} | {crc32_hex} | {sha256_hex[:16]}...")

    with OUT_CSV.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=["run_id", "folder", "filename", "size_bytes", "crc32", "sha256"])
        w.writeheader()
        w.writerows(rows)
    print(f"Wrote {len(rows)} rows to {OUT_CSV}")


if __name__ == "__main__":
    main()
