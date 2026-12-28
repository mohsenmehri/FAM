#!/usr/bin/env python3
"""
Stage 12.2 — Pure-Python PDF generator for FAM_Stage12_2_Stop_Atlas_FA.pdf.
Creates a 38-page forensic atlas: 1 cover/summary page + 1 page per unique stop (37 stops).
Uses only Python stdlib (no external dependencies).
"""
import csv
from collections import defaultdict
from pathlib import Path

BASE = Path("FAM_Stage12_Advanced_Signal_Recovery")
RES = BASE / "results"
OUT_PDF = BASE / "FAM_Stage12_2_Stop_Atlas_FA.pdf"


def pdf_escape(s: str) -> str:
    s = (s or "").encode("latin-1", "replace").decode("latin-1")
    return s.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")


def make_page_stream(lines):
    cmds = ["BT", "/F1 10 Tf", "40 800 Td", "13 TL"]
    for i, (font, size, text) in enumerate(lines):
        if i == 0:
            cmds.append(f"/{font} {size} Tf")
        else:
            cmds.append(f"/{font} {size} Tf")
        cmds.append(f"({pdf_escape(text)}) Tj T*")
    cmds.append("ET")
    return "\n".join(cmds).encode("latin-1")


def write_pdf(page_streams, out_path: Path):
    objs = []
    # 1: Catalog, 2: Pages, 3: F1 Helvetica, 4: F2 Helvetica-Bold, 5: F3 Courier
    objs.append(b"1 0 obj\n<< /Type /Catalog /Pages 2 0 R >>\nendobj\n")
    page_obj_nums = [6 + i * 2 for i in range(len(page_streams))]
    kids = " ".join(f"{n} 0 R" for n in page_obj_nums)
    objs.append(f"2 0 obj\n<< /Type /Pages /Kids [{kids}] /Count {len(page_streams)} >>\nendobj\n".encode("latin-1"))
    objs.append(b"3 0 obj\n<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>\nendobj\n")
    objs.append(b"4 0 obj\n<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica-Bold >>\nendobj\n")
    objs.append(b"5 0 obj\n<< /Type /Font /Subtype /Type1 /BaseFont /Courier >>\nendobj\n")

    for i, stream in enumerate(page_streams):
        pnum = 6 + i * 2
        cnum = pnum + 1
        objs.append(
            f"{pnum} 0 obj\n<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] "
            f"/Resources << /Font << /F1 3 0 R /F2 4 0 R /F3 5 0 R >> >> /Contents {cnum} 0 R >>\nendobj\n".encode("latin-1")
        )
        objs.append(
            f"{cnum} 0 obj\n<< /Length {len(stream)} >>\nstream\n".encode("latin-1")
            + stream
            + b"\nendstream\nendobj\n"
        )

    buf = bytearray(b"%PDF-1.4\n")
    offsets = [0]
    for obj in objs:
        offsets.append(len(buf))
        buf.extend(obj)
    xref_pos = len(buf)
    buf.extend(f"xref\n0 {len(offsets)}\n0000000000 65535 f \n".encode("latin-1"))
    for off in offsets[1:]:
        buf.extend(f"{off:010d} 00000 n \n".encode("latin-1"))
    buf.extend(
        f"trailer\n<< /Size {len(offsets)} /Root 1 0 R >>\nstartxref\n{xref_pos}\n%%EOF\n".encode("latin-1")
    )
    out_path.write_bytes(bytes(buf))


def main():
    stops = list(csv.DictReader((RES / "10_all_37_unique_stop_forensics.csv").open(encoding="utf-8")))
    matched_by_stop = defaultdict(list)
    for r in csv.DictReader((RES / "11_stop_matched_wins.csv").open(encoding="utf-8")):
        matched_by_stop[r["StopSignalID"]].append(r)

    pages = []
    # Cover page
    cover = [
        ("F2", 18, "FAM Stage 12.2 - Unique Stop Forensic Atlas"),
        ("F1", 11, "Dataset: 8 Real Stage 11 MT5 Backtests (Pinned commit 4886498ca311)"),
        ("F1", 11, "Branch: arena/53546dc1-fam | Stage 12.1 base: 61719e442143"),
        ("F1", 11, ""),
        ("F2", 12, "Summary:"),
        ("F1", 10, f"Total Unique Stops: {len(stops)}"),
        ("F1", 10, "Total Matched Wins: 185 (5 pre-entry matched wins per stop, 173 unique wins)"),
        ("F1", 10, "Note: $300 stop is research-only; R36 is conditional virtual path, not real account sim."),
        ("F1", 10, "Full Persian commentary is in REPORT_STAGE12_2_STOP_FORENSICS_FA.md."),
        ("F1", 10, "Actual MT5 StopScreenshots PNG paths are recorded on each stop page."),
        ("F1", 10, ""),
        ("F2", 11, "Index of 37 Unique Stops:"),
    ]
    for i in range(0, len(stops), 2):
        s1 = stops[i]
        line = f"  #{s1['SignalID']:>4s} {s1['SignalTime'][:10]} {s1['Direction']:<4s} R36={s1['R36_MinGross']:<10s}"
        if i + 1 < len(stops):
            s2 = stops[i + 1]
            line += f" | #{s2['SignalID']:>4s} {s2['SignalTime'][:10]} {s2['Direction']:<4s} R36={s2['R36_MinGross']}"
        cover.append(("F3", 8, line))
    pages.append(make_page_stream(cover))

    # One page per unique stop
    for idx, s in enumerate(stops, start=1):
        sid = s["SignalID"]
        lines = [
            ("F2", 15, f"Stop #{idx:02d}/37  |  SignalID {sid}  ({s['Direction']})"),
            ("F1", 10, f"SignalTime: {s['SignalTime']}   |   CloseTime: {s['CloseTime']}   |   MaxStep: {s['MaxStep']}"),
            ("F1", 10, f"FailureFamily: {s['FailureFamily']}"),
            ("F1", 10, ""),
            ("F2", 11, "Filter Acceptance / Block Matrix:"),
            ("F3", 9, f"Accepted ({s['AcceptedCount']}): {s['AcceptedRuns']}"),
            ("F3", 9, f"Blocked  ({8 - int(s['AcceptedCount'])}): {s['BlockedRuns']}"),
            ("F3", 9, f"SetupIDs: {s['SetupIDs']}"),
            ("F1", 10, ""),
            ("F2", 11, "Pre-Entry Features & Outcome:"),
            ("F3", 9, f"FinalEvent      : {s['FinalEvent']}   | FinalProfit: {s['FinalProfit']} USD"),
            ("F3", 9, f"RSI_M5_Slope5   : {s['RSI_M5_Slope5']}"),
            ("F3", 9, f"GannAligned     : {s['GannAligned']}   | DI_AgainstCount: {s['DI_AgainstCount']}"),
            ("F3", 9, f"ATR_M1          : {s['ATR_M1']}   | ReferencePrice: {s['ReferencePrice']}"),
            ("F3", 9, f"R35D MAE / MFE  : {s['R35D_MAEPrice']} / {s['R35D_MFEPrice']}"),
            ("F3", 9, f"R36 MinGross    : {s['R36_MinGross']}   | Status: {s['R36_Status']}"),
            ("F1", 10, ""),
            ("F2", 11, "Actual MT5 StopScreenshot Reference:"),
            ("F3", 8, (s["Screenshot"] or "None")[:95]),
            ("F1", 10, ""),
            ("F2", 11, "5 Pre-Entry Matched Profitable Wins (no outcome/MAE/MFE matching):"),
            ("F3", 8, "Rank | WinID | DaysDiff | Win_ATR  | DI_Ag | Gann | WinProfit | MaxStep"),
            ("F3", 8, "-----+-------+----------+----------+-------+------+-----------+--------"),
        ]
        for mw in matched_by_stop[sid]:
            lines.append((
                "F3", 8,
                f"  {mw['MatchRank']}  | {mw['WinSignalID']:>5s} | {mw['DaysDiff']:>8s} | {mw['Win_ATR_M1']:>8s} "
                f"| {mw['Win_DI_AgainstCount']:>5s} | {mw['Win_GannAligned']:>4s} | {mw['Win_FinalProfit']:>9s} | {mw['Win_MaxStep']:>7s}"
            ))
        pages.append(make_page_stream(lines))

    write_pdf(pages, OUT_PDF)
    print(f"Wrote {len(pages)} pages to {OUT_PDF} ({OUT_PDF.stat().st_size} bytes)")


if __name__ == "__main__":
    main()
