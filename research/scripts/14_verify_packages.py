#!/usr/bin/env python3
"""Stage 33 - hash / integrity verification of the four 2026 research packages.

The four archives were published on Google Drive (folder
1L8GcRLq9BIYYw653VxZAK__gnjtrKnIP).  The sandbox has no egress to Google
(TLS to any *.google.com host is reset during ClientHello), so the archives can
only enter the workspace as chat attachments / a workspace copy.  This script is
the verification harness that runs the moment the bytes are present:

  1. locate each archive anywhere under the repo, ./dropbox, $HOME or /tmp
  2. archive-level SHA256 + CRC32 (first and last 4 bytes of a zip are the
     signature/end-of-central-directory, so a truncated copy is detectable)
  3. per-member CRC32 from the central directory re-computed against the
     decompressed bytes, plus zipfile.testzip() integrity sweep
  4. compare the observed size against the size Google Drive reports
  5. emit PACKAGE_SOURCE_INVENTORY.csv (what Drive says exists) and
     PACKAGE_HASH_VERIFICATION.csv / PACKAGE_MEMBER_INVENTORY.csv (what we hold)

Nothing here is inferred: a package with no local bytes is reported as
NOT_RECEIVED, never as verified.
"""
from __future__ import annotations

import glob
import os
import sys
import zipfile
import zlib

import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from fam_common import TAB, REPO, crc32_file, sha256_file  # noqa: E402

# ---------------------------------------------------------------- Drive listing
# Captured 2027-01-01 from the public folder page (sign-in no longer required).
DRIVE_FOLDER = "1L8GcRLq9BIYYw653VxZAK__gnjtrKnIP"
DRIVE_FILES = [
    dict(name="FAM_Stage24_CoreRisk_Research.zip",
         file_id="1-jDi-W3bGnf0K__exrA8HTreRFUs11LL",
         size_drive=3_800_000, size_label="3.8 MB"),
    dict(name="FAM_Stage24_Final_Audit.zip",
         file_id="1gW_6nQzqX-PLAfSitaHLysZT8iS1lwW4",
         size_drive=15_000, size_label="15 KB"),
    dict(name="FAM_Stage25_Ladder_Risk_Research.zip",
         file_id="18nS-0dRBoBVc9xQ7URUWbxke5hN10qbH",
         size_drive=1_900_000, size_label="1.9 MB"),
    dict(name="FAM_Stage26_Adaptive_Ladder_Risk_Research (1).zip",
         file_id="1Eek-SWw8KzHQmxf4lnlrbbBlxvIfd5-6",
         size_drive=7_100_000, size_label="7.1 MB"),
]

SEARCH_DIRS = [REPO, os.path.join(REPO, "dropbox"), os.path.expanduser("~"),
               "/tmp/fam_incoming", "/tmp/fam", "/tmp"]


def locate(name: str) -> str | None:
    """Find an archive by name, tolerating the '(1)' Drive duplicate suffix."""
    stem = name.replace(" (1).zip", "").replace(".zip", "")
    pats = [f"{stem}.zip", f"{stem}*.zip", f"{stem}.ZIP"]
    for d in SEARCH_DIRS:
        if not os.path.isdir(d):
            continue
        for pat in pats:
            hits = sorted(glob.glob(os.path.join(d, pat)))
            hits = [h for h in hits if os.path.isfile(h)]
            if hits:
                return hits[0]
    return None


def archive_level(path: str) -> dict:
    """SHA256/CRC32 of the whole file plus zip signature sanity checks."""
    with open(path, "rb") as fh:
        head = fh.read(4)
        # EOCD record = 22 bytes + optional comment (<=65535); scan for its
        # signature inside the legal tail window rather than at a fixed offset.
        size = os.fstat(fh.fileno()).st_size
        fh.seek(max(0, size - 65557))
        tail = fh.read()
    ok_sig = head[:2] == b"PK"
    ok_eocd = b"PK\x05\x06" in tail
    return dict(sha256=sha256_file(path), crc32=crc32_file(path),
                size=os.path.getsize(path), local_header_ok=ok_sig,
                eocd_ok=ok_eocd)


def members(path: str) -> pd.DataFrame:
    """Per-member CRC from the central directory vs the decompressed bytes."""
    rows = []
    with zipfile.ZipFile(path) as zf:
        testzip = zf.testzip()  # None == every member passed its CRC check
        for info in zf.infolist():
            try:
                data = zf.read(info)
                crc_calc = zlib.crc32(data) & 0xFFFFFFFF
                good = crc_calc == info.CRC
            except Exception as exc:  # noqa: BLE001
                crc_calc, good = -1, False
                rows.append(dict(member=info.filename, size_uncompressed=info.file_size,
                                 crc_stored=None, crc_recomputed=None,
                                 crc_match=False, error=str(exc)[:80]))
                continue
            rows.append(dict(member=info.filename,
                             size_uncompressed=info.file_size,
                             size_compressed=info.compress_size,
                             crc_stored=f"{info.CRC:08x}",
                             crc_recomputed=f"{crc_calc:08x}",
                             crc_match=bool(good),
                             error=""))
    df = pd.DataFrame(rows)
    df.attrs["testzip"] = testzip
    return df


def main() -> None:
    src_rows, ver_rows, member_frames = [], [], []

    for meta in DRIVE_FILES:
        src_rows.append(dict(
            package=meta["name"], drive_file_id=meta["file_id"],
            drive_folder=DRIVE_FOLDER, size_label=meta["size_label"],
            drive_url=f"https://drive.google.com/file/d/{meta['file_id']}/view",
        ))

        path = locate(meta["name"])
        if path is None:
            ver_rows.append(dict(
                package=meta["name"], status="NOT_RECEIVED", local_path="",
                size_bytes=None, size_matches_drive=None, sha256="", crc32="",
                local_header_ok=None, eocd_ok=None, n_members=None,
                members_crc_failed=None, testzip_clean=None,
                note="no bytes in workspace; sandbox has no egress to google.com"))
            continue

        try:
            arc = archive_level(path)
        except Exception as exc:  # noqa: BLE001
            ver_rows.append(dict(package=meta["name"], status=f"UNREADABLE: {exc}"[:80],
                                 local_path=os.path.relpath(path, REPO),
                                 size_bytes=None, size_matches_drive=None, sha256="",
                                 crc32="", local_header_ok=None, eocd_ok=None,
                                 n_members=None, members_crc_failed=None,
                                 testzip_clean=None, note=""))
            continue

        try:
            mdf = members(path)
            member_frames.append(mdf.assign(package=meta["name"]))
            n_members = len(mdf)
            n_bad = int((~mdf["crc_match"]).sum())
            testzip_clean = mdf.attrs.get("testzip") is None
        except Exception as exc:  # noqa: BLE001
            n_members, n_bad, testzip_clean = None, None, False

        # Drive rounds the label ("3.8 MB"); accept +/- 6% before flagging.
        size_ok = (abs(arc["size"] - meta["size_drive"]) /
                   max(meta["size_drive"], 1)) <= 0.06
        status = "VERIFIED" if (arc["eocd_ok"] and n_bad == 0 and testzip_clean) \
            else "INTEGRITY_FAIL"

        ver_rows.append(dict(
            package=meta["name"], status=status,
            local_path=os.path.relpath(path, REPO), size_bytes=arc["size"],
            size_matches_drive=bool(size_ok), sha256=arc["sha256"],
            crc32=arc["crc32"], local_header_ok=arc["local_header_ok"],
            eocd_ok=arc["eocd_ok"], n_members=n_members,
            members_crc_failed=n_bad, testzip_clean=testzip_clean,
            note=""))

    src = pd.DataFrame(src_rows)
    ver = pd.DataFrame(ver_rows)
    src.to_csv(os.path.join(TAB, "PACKAGE_SOURCE_INVENTORY.csv"), index=False)
    ver.to_csv(os.path.join(TAB, "PACKAGE_HASH_VERIFICATION.csv"), index=False)
    if member_frames:
        pd.concat(member_frames, ignore_index=True).to_csv(
            os.path.join(TAB, "PACKAGE_MEMBER_INVENTORY.csv"), index=False)

    print(src[["package", "size_label", "drive_file_id"]].to_string(index=False))
    print()
    print(ver[["package", "status", "size_bytes", "sha256",
               "crc32"]].to_string(index=False))


if __name__ == "__main__":
    main()
