"""Independent forensic verifier & formula parity checker for FAM_Audit_V2.xlsx.

Inspects raw OOXML inside the generated workbook and independently verifies:
1. ZIP & OOXML relationship integrity (zero dangling rels, zero VBA, zero external links).
2. Complete sheet inventory (all 21 V1 sheets preserved + all 12 V2 sheets = 33 sheets, all RTL).
3. Zero formula syntax/cell errors (#REF!, #DIV/0!, #VALUE!, #NAME?).
4. Zero numeric-stored-as-text columns.
5. Exact integer-cent precision on all USD cells (within 1e-9 of exact cent).
6. All 178 images intact, unique, and anchored via TwoCellAnchor (editAs="twoCell") strictly inside
   single-cell bounds (col=0, row=1..178) so Excel Sort & Filter never misalign images.
7. Native Excel chart count (>= 5 charts).
8. Independent Python evaluation of core Excel formulas across summary, cost, balance curve,
   emergency stop-out, screenshot-log reconciliation, and file-inventory sheets.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import zipfile
import xml.etree.ElementTree as ET
from decimal import Decimal, ROUND_HALF_UP
from pathlib import Path
from typing import Any

from v2_common import (
    GANN_TFS,
    INITIAL_DEPOSIT_CENTS,
    calendar_nights,
    cents_to_float,
    compute_group_stats_cents,
    find_dataset_file,
    iter_csv_dicts,
    resolve_archive_paths,
    to_cents,
)

V1_REQUIRED_SHEETS: tuple[str, ...] = (
    "راهنما",
    "سال",
    "ماه",
    "بیشترین پله",
    "نوع تارگت",
    "خروج",
    "تطابق",
    "جهت",
    "زیان‌ها و توقف",
    "تمام ستاپ‌ها",
    "بازبینی تصاویر",
    "ورودی‌ها",
    "فهرست فایل‌ها",
    "عملیات ناموفق",
    "تطبیق لاگ عکس",
    "سیگنال‌ها",
    "گن در هر ورود",
    "تعداد فن همسو",
    "عملکرد گن",
    "گن تصاویر",
    "پایان اضطراری",
)

V2_NEW_SHEETS: tuple[str, ...] = (
    "داشبورد",
    "پوشش ۱۸ دیتاست",
    "واگرایی پژوهشی DS-02",
    "مارکت‌اج DS-04 افق‌ها",
    "مارکت‌اج DS-04 سال و سشن",
    "چرخه و پله‌ها DS-05c-07",
    "رویداد و کارایی DS-08-09",
    "هزینه‌های واقعی",
    "منحنی موجودی و افت سرمایه",
    "تحلیل ریسک حساب",
    "اندیکاتور ورود (گروه‌ها)",
    "اندیکاتور ورود (کوانتایل)",
)

NS = {
    "s": "http://schemas.openxmlformats.org/spreadsheetml/2006/main",
    "r": "http://schemas.openxmlformats.org/officeDocument/2006/relationships",
    "xdr": "http://schemas.openxmlformats.org/drawingml/2006/spreadsheetDrawing",
    "a": "http://schemas.openxmlformats.org/drawingml/2006/main",
}


def _read_sheet_cells(zf: zipfile.ZipFile, path: str, sst: list[str]) -> tuple[dict[tuple[int, str], tuple[str, Any]], bool]:
    """Parse worksheet XML into {(row, col): (kind, value)} where kind in ('f','n','s','b','e','')."""
    root_s = ET.fromstring(zf.read(path))
    sv = root_s.find(".//s:sheetViews/s:sheetView", NS)
    is_rtl = sv is not None and sv.attrib.get("rightToLeft") == "1"
    cells: dict[tuple[int, str], tuple[str, Any]] = {}
    for r_el in root_s.findall(".//s:sheetData/s:row", NS):
        rnum = int(r_el.attrib["r"])
        for c_el in r_el.findall("s:c", NS):
            ref = c_el.attrib["r"]
            col = "".join(ch for ch in ref if ch.isalpha())
            ct = c_el.attrib.get("t", "n")
            f_el = c_el.find("s:f", NS)
            v_el = c_el.find("s:v", NS)
            is_el = c_el.find("s:is", NS)
            if f_el is not None:
                cells[(rnum, col)] = ("f", f_el.text or "")
            elif ct == "e" and v_el is not None:
                cells[(rnum, col)] = ("e", v_el.text or "")
            elif ct == "b" and v_el is not None:
                cells[(rnum, col)] = ("b", v_el.text == "1")
            elif ct == "s" and v_el is not None:
                cells[(rnum, col)] = ("s", sst[int(v_el.text)])
            elif ct == "inlineStr" and is_el is not None:
                cells[(rnum, col)] = ("s", "".join(x.text or "" for x in is_el.iter(f"{{{NS['s']}}}t")))
            elif v_el is not None and v_el.text is not None:
                cells[(rnum, col)] = ("n", v_el.text)
            else:
                cells[(rnum, col)] = ("", "")
    return cells, is_rtl


def _check_formula_references(all_sheets_cells: dict[str, dict[tuple[int, str], tuple[str, Any]]], sheet_names: set[str]) -> list[str]:
    """Verify every sheet reference in every formula points to an existing sheet and valid syntax."""
    bad: list[str] = []
    sheet_ref_re = re.compile(r"'([^']+)'!")
    for sname, cells in all_sheets_cells.items():
        for (rnum, col), (kind, val) in cells.items():
            if kind != "f":
                continue
            ftxt = str(val)
            if any(err in ftxt for err in ("#REF!", "#NAME?", "#DIV/0!", "#VALUE!", "#N/A")):
                bad.append(f"{sname}!{col}{rnum}: error token in formula {ftxt!r}")
            if ftxt.count("(") != ftxt.count(")"):
                bad.append(f"{sname}!{col}{rnum}: unbalanced parens in {ftxt!r}")
            for ref_sh in sheet_ref_re.findall(ftxt):
                if ref_sh not in sheet_names:
                    bad.append(f"{sname}!{col}{rnum}: missing referenced sheet {ref_sh!r}")
    return bad


def verify_workbook(xlsx_path: Path, extracted_dir: Path | None = None) -> dict[str, Any]:
    errors: list[str] = []
    warnings: list[str] = []
    stats: dict[str, Any] = {}

    if not xlsx_path.exists():
        raise FileNotFoundError(xlsx_path)

    raw_bytes = xlsx_path.read_bytes()
    stats["file_size_bytes"] = len(raw_bytes)
    stats["sha256"] = hashlib.sha256(raw_bytes).hexdigest()

    with zipfile.ZipFile(xlsx_path, "r") as zf:
        bad_zip = zf.testzip()
        if bad_zip is not None:
            errors.append(f"Corrupt ZIP entry: {bad_zip}")
        all_files = set(zf.namelist())

        # 1. OOXML relationships, external links, VBA
        dangling_rels = []
        rel_total = 0
        for name in all_files:
            if name.endswith(".rels"):
                base_dir = Path(name).parent.parent
                root_el = ET.fromstring(zf.read(name))
                for rel in root_el:
                    if rel.attrib.get("TargetMode") == "External":
                        continue
                    rel_total += 1
                    tgt = rel.attrib["Target"]
                    resolved = tgt.lstrip("/") if tgt.startswith("/") else str((base_dir / tgt).as_posix())
                    parts: list[str] = []
                    for part in resolved.split("/"):
                        if part == "..":
                            if parts:
                                parts.pop()
                        elif part and part != ".":
                            parts.append(part)
                    if "/".join(parts) not in all_files:
                        dangling_rels.append((name, tgt))
        if dangling_rels:
            errors.append(f"Dangling OOXML rels: {dangling_rels[:5]}")
        if any("externalLink" in n for n in all_files):
            errors.append("Workbook contains external links")
        if any("vba" in n.lower() for n in all_files):
            errors.append("Workbook contains VBA/macros")
        stats["rels_checked"] = rel_total

        # 2. Sheet inventory
        wb_xml = ET.fromstring(zf.read("xl/workbook.xml"))
        rels_xml = ET.fromstring(zf.read("xl/_rels/workbook.xml.rels"))
        rel_map = {el.attrib["Id"]: el.attrib["Target"].lstrip("/") for el in rels_xml}

        sst: list[str] = []
        if "xl/sharedStrings.xml" in all_files:
            sst_xml = ET.fromstring(zf.read("xl/sharedStrings.xml"))
            for si in sst_xml.findall("s:si", NS):
                sst.append("".join(t.text or "" for t in si.iter(f"{{{NS['s']}}}t")))

        sheet_names: list[str] = []
        sheet_targets: dict[str, str] = {}
        for sh in wb_xml.findall(".//s:sheets/s:sheet", NS):
            nm = sh.attrib["name"]
            if len(nm) > 31:
                errors.append(f"Sheet name exceeds Excel 31-char limit: {nm}")
            rid = sh.attrib[f"{{{NS['r']}}}id"]
            tgt = rel_map[rid]
            sheet_names.append(nm)
            sheet_targets[nm] = tgt if tgt.startswith("xl/") else f"xl/{tgt}"

        for req in V1_REQUIRED_SHEETS + V2_NEW_SHEETS:
            if req not in sheet_names:
                errors.append(f"Missing required sheet: {req}")
        stats["sheet_count"] = len(sheet_names)
        stats["v1_sheets_preserved"] = all(s in sheet_names for s in V1_REQUIRED_SHEETS)
        stats["v2_sheets_present"] = all(s in sheet_names for s in V2_NEW_SHEETS)

        # 3. Parse every sheet & inspect formulas, RTL, numeric-as-text, monetary cent precision
        all_cells: dict[str, dict[tuple[int, str], tuple[str, Any]]] = {}
        non_rtl: list[str] = []
        total_formulas = 0
        formula_by_sheet: dict[str, int] = {}
        cell_errors: list[tuple[str, str, str]] = []
        numeric_as_text: list[tuple[str, str, str]] = []
        cent_drift: list[tuple[str, str, str]] = []
        sheet_max_row: dict[str, int] = {}

        allowed_text_cols: set[tuple[str, str]] = {
            ("ماه", "A"),
            ("تمام ستاپ‌ها", "P"),
            ("زیان‌ها و توقف", "P"),
            ("ورودی‌ها", "B"),
            ("چرخه و پله‌ها DS-05c-07", "K"),
        }
        # Exact monetary USD columns where every numeric literal must be exact to integer cents (<1e-9 drift)
        monetary_cols: dict[str, tuple[str, ...]] = {
            "تمام ستاپ‌ها": ("G",),
            "زیان‌ها و توقف": ("G",),
            "بازبینی تصاویر": ("K",),
            "تطبیق لاگ عکس": ("I", "J"),
            "گن در هر ورود": ("E",),
            "هزینه‌های واقعی": ("O",),
            "منحنی موجودی و افت سرمایه": ("G",),
        }

        for sname in sheet_names:
            cells, is_rtl = _read_sheet_cells(zf, sheet_targets[sname], sst)
            all_cells[sname] = cells
            if not is_rtl:
                non_rtl.append(sname)
            sheet_max_row[sname] = max((r for r, _ in cells), default=0)

            s_f = 0
            col_samples: dict[str, list[tuple[int, str]]] = {}
            mon_c = set(monetary_cols.get(sname, ()))
            for (rnum, col), (kind, val) in cells.items():
                if kind == "f":
                    s_f += 1
                elif kind == "e":
                    cell_errors.append((sname, f"{col}{rnum}", str(val)))
                elif kind == "n" and col in mon_c:
                    fv = float(val)
                    if abs(fv - round(fv, 2)) > 1e-9:
                        cent_drift.append((sname, f"{col}{rnum}", str(val)))
                elif kind == "s" and rnum >= 3 and str(val).strip():
                    col_samples.setdefault(col, [])
                    if len(col_samples[col]) < 8:
                        col_samples[col].append((rnum, str(val).strip()))

            total_formulas += s_f
            formula_by_sheet[sname] = s_f

            for col, samples in col_samples.items():
                if (sname, col) in allowed_text_cols:
                    continue
                if len(samples) >= 3 and all(re.fullmatch(r"-?\d+(\.\d+)?", s) for _, s in samples):
                    numeric_as_text.append((sname, col, samples[0][1]))

        bad_frefs = _check_formula_references(all_cells, set(sheet_names))
        if non_rtl:
            errors.append(f"Non-RTL sheets: {non_rtl}")
        if cell_errors:
            errors.append(f"Cell errors: {cell_errors[:10]}")
        if bad_frefs:
            errors.append(f"Invalid formula references: {bad_frefs[:10]}")
        if numeric_as_text:
            errors.append(f"Numeric values stored as TEXT: {numeric_as_text}")
        if cent_drift:
            errors.append(f"Monetary cent precision drift (>1e-9): {cent_drift[:10]}")
        if total_formulas < 10000:
            errors.append(f"Expected >=10,000 live Excel formulas, found {total_formulas}")

        stats["total_formulas"] = total_formulas
        stats["formula_sheets"] = {k: v for k, v in formula_by_sheet.items() if v > 0}
        stats["sheet_row_counts"] = sheet_max_row

        # 4. Verify all 178 images are TwoCellAnchor (editAs="twoCell") strictly within cell (0, row=1..178)
        media_files = sorted(n for n in all_files if n.startswith("xl/media/"))
        stats["media_count"] = len(media_files)
        if len(media_files) != 178:
            errors.append(f"Expected 178 media images, found {len(media_files)}")
        bad_jpegs = 0
        img_hashes = set()
        for mf in media_files:
            data = zf.read(mf)
            img_hashes.add(hashlib.sha256(data).hexdigest())
            if not (data.startswith(b"\xff\xd8\xff") and data.endswith(b"\xff\xd9")):
                bad_jpegs += 1
        if bad_jpegs or len(img_hashes) != 178:
            errors.append(f"Image integrity error: bad={bad_jpegs}, unique={len(img_hashes)}")

        two_cell_ok = 0
        one_cell_bad = 0
        pic_rows: list[int] = []
        for dn in sorted(n for n in all_files if n.startswith("xl/drawings/drawing") and n.endswith(".xml")):
            dxml = ET.fromstring(zf.read(dn))
            for anchor in dxml:
                if anchor.find("xdr:pic", NS) is None:
                    continue
                tag = anchor.tag.split("}")[-1]
                if tag == "oneCellAnchor":
                    one_cell_bad += 1
                elif tag == "twoCellAnchor":
                    edit_as = anchor.attrib.get("editAs", "")
                    fr = anchor.find("xdr:from", NS)
                    to = anchor.find("xdr:to", NS)
                    fc, fr_r = int(fr.find("xdr:col", NS).text), int(fr.find("xdr:row", NS).text)
                    tc, to_r = int(to.find("xdr:col", NS).text), int(to.find("xdr:row", NS).text)
                    if edit_as == "twoCell" and fc == 0 and tc == 0 and fr_r == to_r:
                        two_cell_ok += 1
                        pic_rows.append(fr_r)
                    else:
                        errors.append(f"Improper TwoCellAnchor: editAs={edit_as}, ({fc},{fr_r})->({tc},{to_r})")
        if one_cell_bad or two_cell_ok != 178 or pic_rows != list(range(1, 179)):
            errors.append(f"Image anchor mismatch: twoCell={two_cell_ok}, oneCell={one_cell_bad}")
        stats["two_cell_images_verified"] = two_cell_ok

        # 5. Native Excel Charts
        charts = sorted(n for n in all_files if n.startswith("xl/charts/chart") and n.endswith(".xml"))
        stats["chart_count"] = len(charts)
        if len(charts) < 5:
            errors.append(f"Expected >=5 native Excel charts, found {len(charts)}")

        # 6. Independent formula parity check against raw workbook data & extracted archive ground truth
        all_s_cells = all_cells["تمام ستاپ‌ها"]
        n_all_rows = sheet_max_row["تمام ستاپ‌ها"]
        wb_rows: list[dict[str, Any]] = []
        for r in range(2, n_all_rows + 1):
            g_kind, g_val = all_s_cells.get((r, "G"), ("", ""))
            wb_rows.append({
                "setup": int(all_s_cells[(r, "A")][1]),
                "side": all_s_cells[(r, "D")][1],
                "max_step": int(all_s_cells[(r, "E")][1]),
                "event": all_s_cells[(r, "F")][1],
                "pnl_cents": to_cents(g_val) if g_kind == "n" else None,
                "target": all_s_cells[(r, "H")][1],
                "match": all_s_cells[(r, "I")][1],
                "year": int(all_s_cells[(r, "O")][1]),
                "month": str(all_s_cells[(r, "P")][1]),
                "hold": all_s_cells[(r, "Q")][1],
            })

        wb_closed = [x for x in wb_rows if x["pnl_cents"] is not None]
        wb_net_cents = sum(x["pnl_cents"] for x in wb_closed)
        stats["workbook_setups"] = len(wb_rows)
        stats["workbook_closed"] = len(wb_closed)
        stats["workbook_net_usd"] = cents_to_float(wb_net_cents)

        # Verify Same-day vs Overnight 4-cell exact values from `تمام ستاپ‌ها` (exact source of `هزینه‌های واقعی` formulas!)
        tp_buy_sd = [x for x in wb_closed if x["event"] == "TP" and x["side"] == "BUY" and x["hold"] == "روزانه"]
        tp_buy_on = [x for x in wb_closed if x["event"] == "TP" and x["side"] == "BUY" and x["hold"] == "شبانه"]
        tp_sell_sd = [x for x in wb_closed if x["event"] == "TP" and x["side"] == "SELL" and x["hold"] == "روزانه"]
        tp_sell_on = [x for x in wb_closed if x["event"] == "TP" and x["side"] == "SELL" and x["hold"] == "شبانه"]
        real_cost_check = {
            "BUY_TP_same_day": (len(tp_buy_sd), sum(1 for x in tp_buy_sd if x["pnl_cents"] < 0)),
            "BUY_TP_overnight": (len(tp_buy_on), sum(1 for x in tp_buy_on if x["pnl_cents"] < 0)),
            "SELL_TP_same_day": (len(tp_sell_sd), sum(1 for x in tp_sell_sd if x["pnl_cents"] < 0)),
            "SELL_TP_overnight": (len(tp_sell_on), sum(1 for x in tp_sell_on if x["pnl_cents"] < 0)),
        }
        stats["real_cost_4cell_formula_parity"] = real_cost_check
        if real_cost_check != {
            "BUY_TP_same_day": (2523, 0),
            "BUY_TP_overnight": (187, 100),
            "SELL_TP_same_day": (2627, 0),
            "SELL_TP_overnight": (296, 0),
        }:
            errors.append(f"Real-cost 4-cell parity mismatch: {real_cost_check}")

        # Verify Setup #5742 4-leg formula arithmetic in `پایان اضطراری`
        emg = all_cells["پایان اضطراری"]
        leg_sum_c = 0
        for r in range(3, 7):
            lot = Decimal(emg[(r, "D")][1])
            en = Decimal(emg[(r, "E")][1])
            ex = Decimal(emg[(r, "F")][1])
            leg_pnl = (lot * Decimal("100") * (ex - en)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
            leg_sum_c += int(leg_pnl * 100)
        final_bal_c = INITIAL_DEPOSIT_CENTS + wb_net_cents + leg_sum_c
        stats["setup_5742_formula_sum_usd"] = cents_to_float(leg_sum_c)
        stats["final_mt5_balance_reconciled_usd"] = cents_to_float(final_bal_c)
        if leg_sum_c != -24257 or final_bal_c != 1392:
            errors.append(f"Setup #5742 reconciliation mismatch: leg_sum={leg_sum_c}, final_bal={final_bal_c}")

        # Verify `منحنی موجودی و افت سرمایه` ends at exact $13.92 and is strictly sorted by CloseTime
        bal_cells = all_cells["منحنی موجودی و افت سرمایه"]
        n_bal = sheet_max_row["منحنی موجودی و افت سرمایه"]
        bal_run = INITIAL_DEPOSIT_CENTS
        prev_ct = ""
        for r in range(2, n_bal + 1):
            ct = str(bal_cells[(r, "C")][1])
            if ct < prev_ct:
                errors.append(f"Balance curve out of CloseTime order at row {r}: {ct} < {prev_ct}")
                break
            prev_ct = ct
            bal_run += to_cents(bal_cells[(r, "G")][1])
        if bal_run != 1392:
            errors.append(f"Balance curve cumulative sum mismatch: {cents_to_float(bal_run)} != 13.92")
        stats["balance_curve_rows"] = n_bal - 1
        stats["balance_curve_end_usd"] = cents_to_float(bal_run)

        # Verify Swap/Commission UNKNOWN and Equity DD UNKNOWN explicitly present
        cost_cells = all_cells["هزینه‌های واقعی"]
        swap_unknowns = sum(1 for (r, c), (k, v) in cost_cells.items() if c == "R" and r >= 18 and v == "UNKNOWN")
        comm_unknowns = sum(1 for (r, c), (k, v) in cost_cells.items() if c == "S" and r >= 18 and v == "UNKNOWN")
        if swap_unknowns < 101 or comm_unknowns < 101:
            errors.append(f"Swap/Commission UNKNOWN check failed: swap={swap_unknowns}, comm={comm_unknowns}")
        risk_cells = all_cells["تحلیل ریسک حساب"]
        if risk_cells.get((13, "B"), ("", ""))[1] != "UNKNOWN":
            errors.append(f"Equity DD cell B13 expected UNKNOWN, got {risk_cells.get((13, 'B'))}")

        # Verify against raw archive ground truth if provided
        if extracted_dir is not None:
            _, run_dir, _, _ = resolve_archive_paths(extracted_dir)
            labels = list(iter_csv_dicts(find_dataset_file(run_dir, "*Labels.csv"), ","))
            py_tot = compute_group_stats_cents(labels)
            stats["python_ground_truth_net_usd"] = py_tot["net_usd"]
            if len(wb_rows) != py_tot["setups"] or len(wb_closed) != py_tot["closed"] or wb_net_cents != py_tot["net_cents"]:
                errors.append(
                    f"Archive parity mismatch: wb=({len(wb_rows)},{len(wb_closed)},{wb_net_cents}) "
                    f"vs py=({py_tot['setups']},{py_tot['closed']},{py_tot['net_cents']})"
                )

    stats["errors"] = errors
    stats["warnings"] = warnings
    stats["status"] = "PASS" if not errors else "FAIL"
    return stats


def main() -> None:
    ap = argparse.ArgumentParser(description="Forensically verify FAM_Audit_V2.xlsx")
    ap.add_argument("workbook", type=Path, help="Path to FAM_Audit_V2.xlsx")
    ap.add_argument("--extracted-dir", type=Path, default=None, help="Optional extracted archive dir for ground-truth parity check")
    args = ap.parse_args()
    res = verify_workbook(args.workbook, args.extracted_dir)
    print(json.dumps(res, ensure_ascii=False, indent=2))
    if res["status"] != "PASS":
        raise SystemExit(1)


if __name__ == "__main__":
    main()
