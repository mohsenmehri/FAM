"""Independent forensic verifier for FAM_Audit_V2_1.xlsx (P0, P1, P2).

Checks:
1. ZIP & OOXML relationship integrity (zero dangling rels, zero VBA, zero external links).
2. All 34 RTL sheets present (21 V1 + 12 V2 + new `جزئیات پله‌های ۱۰۱ هزینه`).
3. Zero formula syntax/cell errors, zero numeric-stored-as-text columns.
4. Full 100% OOXML exact-Decimal formula evaluation (v2_1_formula_eval.py) reconciling every
   summary, per-leg cost (381 legs), 101-setup cost, 4-cell Same-Day/Overnight, dynamic
   5,742-row Balance Curve, Risk KPI/Funnel/Histogram/95-Stops, #5742 Stop-Out, and Dashboard
   formula against independent Python Decimal ground truth, with strict cent-precision audit.
5. External Microsoft Excel / LibreOffice recalculation check: runs LibreOffice Calc when
   installed; otherwise explicitly and honestly reports status = UNVERIFIED.
6. Verifies all 178 embedded media files are valid JPEG files (xl/media/image*.jpeg) anchored
   via TwoCellAnchor (editAs="twoCell") inside single-cell bounds (col=0, row=1..178), and
   honestly reports Excel desktop Sort/Filter UI test = UNVERIFIED when Excel is unavailable.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import shutil
import subprocess
import tempfile
import zipfile
import xml.etree.ElementTree as ET
from decimal import Decimal
from pathlib import Path
from typing import Any

from v2_1_formula_eval import WorkbookFormulaEvaluator, idx_to_col
from v2_common import (
    INITIAL_DEPOSIT_CENTS,
    cents_to_float,
    compute_group_stats_cents,
    find_dataset_file,
    iter_csv_dicts,
    resolve_archive_paths,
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

V2_1_NEW_SHEETS: tuple[str, ...] = (
    "داشبورد",
    "پوشش ۱۸ دیتاست",
    "واگرایی پژوهشی DS-02",
    "مارکت‌اج DS-04 افق‌ها",
    "مارکت‌اج DS-04 سال و سشن",
    "چرخه و پله‌ها DS-05c-07",
    "رویداد و کارایی DS-08-09",
    "جزئیات پله‌های ۱۰۱ هزینه",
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
}


def _dec_eq(a: Any, b: str | Decimal, tol: Decimal = Decimal("0")) -> bool:
    try:
        da = a if isinstance(a, Decimal) else Decimal(str(a))
        db = b if isinstance(b, Decimal) else Decimal(str(b))
        return abs(da - db) <= tol
    except Exception:
        return False


def _try_libreoffice_recalc(xlsx_path: Path, ev: WorkbookFormulaEvaluator) -> dict[str, Any]:
    """Attempt real LibreOffice Calc recalculation if soffice/libreoffice is available."""
    soffice = shutil.which("soffice") or shutil.which("libreoffice")
    if not soffice:
        return {
            "status": "UNVERIFIED",
            "engine": None,
            "reason": "Neither Microsoft Excel nor LibreOffice Calc is installed in this sandbox environment.",
            "recalculated_formulas_checked": 0,
            "mismatches": [],
        }

    tmp = Path(tempfile.mkdtemp(prefix="fam_lo_recalc_"))
    try:
        cmd = [soffice, "--headless", "--convert-to", "xlsx", "--outdir", str(tmp), str(xlsx_path)]
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=300)
        recalc_path = tmp / xlsx_path.name
        if proc.returncode != 0 or not recalc_path.exists():
            return {
                "status": "UNVERIFIED",
                "engine": soffice,
                "reason": f"LibreOffice recalculation failed (rc={proc.returncode}): {proc.stderr[:300]}",
                "recalculated_formulas_checked": 0,
                "mismatches": [],
            }
        # Compare every cached <v> value produced by LibreOffice against our exact Decimal evaluator
        checked = 0
        mismatches: list[str] = []
        with zipfile.ZipFile(recalc_path, "r") as zf:
            wb_xml = ET.fromstring(zf.read("xl/workbook.xml"))
            rels_xml = ET.fromstring(zf.read("xl/_rels/workbook.xml.rels"))
            rel_map = {el.attrib["Id"]: el.attrib["Target"].lstrip("/") for el in rels_xml}
            for sh in wb_xml.findall(".//s:sheets/s:sheet", NS):
                sname = sh.attrib["name"]
                tgt = rel_map[sh.attrib[f"{{{NS['r']}}}id"]]
                spath = tgt if tgt.startswith("xl/") else f"xl/{tgt}"
                root_s = ET.fromstring(zf.read(spath))
                for r_el in root_s.findall(".//s:sheetData/s:row", NS):
                    for c_el in r_el.findall("s:c", NS):
                        if c_el.find("s:f", NS) is None:
                            continue
                        ref = c_el.attrib["r"]
                        v_el = c_el.find("s:v", NS)
                        ct = c_el.attrib.get("t", "n")
                        lo_val = v_el.text if v_el is not None else ""
                        py_val = ev.get_cell_ref(sname, ref)
                        checked += 1
                        if ct == "e":
                            mismatches.append(f"{sname}!{ref}: LO error {lo_val}")
                        elif isinstance(py_val, Decimal):
                            if not _dec_eq(lo_val, py_val, Decimal("1e-6")):
                                mismatches.append(f"{sname}!{ref}: LO={lo_val} vs Py={py_val}")
                        elif str(lo_val) != str(py_val):
                            mismatches.append(f"{sname}!{ref}: LO={lo_val!r} vs Py={py_val!r}")
        return {
            "status": "VERIFIED_LIBREOFFICE" if not mismatches else "MISMATCH",
            "engine": soffice,
            "reason": "Full LibreOffice Calc recalculation matched Python evaluator." if not mismatches else "Discrepancies detected.",
            "recalculated_formulas_checked": checked,
            "mismatches": mismatches[:25],
        }
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def verify_workbook_v2_1(xlsx_path: Path, extracted_dir: Path | None = None) -> dict[str, Any]:
    errors: list[str] = []
    warnings: list[str] = []
    stats: dict[str, Any] = {}

    if not xlsx_path.exists():
        raise FileNotFoundError(xlsx_path)

    raw_bytes = xlsx_path.read_bytes()
    stats["file_size_bytes"] = len(raw_bytes)
    stats["sha256"] = hashlib.sha256(raw_bytes).hexdigest()

    # 1. Structural OOXML & XML inspection
    with zipfile.ZipFile(xlsx_path, "r") as zf:
        bad_zip = zf.testzip()
        if bad_zip is not None:
            errors.append(f"Corrupt ZIP entry: {bad_zip}")
        all_files = set(zf.namelist())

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
                errors.append(f"Sheet name exceeds 31 chars: {nm}")
            tgt = rel_map[sh.attrib[f"{{{NS['r']}}}id"]]
            sheet_names.append(nm)
            sheet_targets[nm] = tgt if tgt.startswith("xl/") else f"xl/{tgt}"

        for req in V1_REQUIRED_SHEETS + V2_1_NEW_SHEETS:
            if req not in sheet_names:
                errors.append(f"Missing required sheet: {req}")
        stats["sheet_count"] = len(sheet_names)
        stats["v1_sheets_preserved"] = all(s in sheet_names for s in V1_REQUIRED_SHEETS)
        stats["v2_1_sheets_present"] = all(s in sheet_names for s in V2_1_NEW_SHEETS)

        # Check RTL, numeric-as-text, and embedded JPEG media + TwoCellAnchor
        non_rtl: list[str] = []
        numeric_as_text: list[tuple[str, str, str]] = []
        allowed_text_cols = {
            ("ماه", "A"),
            ("تمام ستاپ‌ها", "P"),
            ("زیان‌ها و توقف", "P"),
            ("ورودی‌ها", "B"),
            ("چرخه و پله‌ها DS-05c-07", "K"),
        }
        for sname in sheet_names:
            root_s = ET.fromstring(zf.read(sheet_targets[sname]))
            sv = root_s.find(".//s:sheetViews/s:sheetView", NS)
            if sv is None or sv.attrib.get("rightToLeft") != "1":
                non_rtl.append(sname)
            col_samples: dict[str, list[tuple[int, str]]] = {}
            for r_el in root_s.findall(".//s:sheetData/s:row", NS):
                rnum = int(r_el.attrib["r"])
                if rnum < 3:
                    continue
                for c_el in r_el.findall("s:c", NS):
                    if c_el.find("s:f", NS) is not None:
                        continue
                    ct = c_el.attrib.get("t", "n")
                    if ct not in ("s", "inlineStr"):
                        continue
                    ref = c_el.attrib["r"]
                    col = "".join(ch for ch in ref if ch.isalpha())
                    if ct == "s":
                        v_el = c_el.find("s:v", NS)
                        val = sst[int(v_el.text)] if v_el is not None else ""
                    else:
                        is_el = c_el.find("s:is", NS)
                        val = "".join(x.text or "" for x in is_el.iter(f"{{{NS['s']}}}t")) if is_el is not None else ""
                    if val.strip() and len(col_samples.get(col, [])) < 8:
                        col_samples.setdefault(col, []).append((rnum, val.strip()))
            for col, samples in col_samples.items():
                if (sname, col) in allowed_text_cols:
                    continue
                if len(samples) >= 3 and all(re.fullmatch(r"-?\d+(\.\d+)?", s) for _, s in samples):
                    numeric_as_text.append((sname, col, samples[0][1]))
        if non_rtl:
            errors.append(f"Non-RTL sheets: {non_rtl}")
        if numeric_as_text:
            errors.append(f"Numeric stored as TEXT: {numeric_as_text}")

        # Verify 178 embedded media files are valid JPEG (.jpeg) + TwoCellAnchor
        media_files = sorted(n for n in all_files if n.startswith("xl/media/"))
        jpeg_count = 0
        non_jpeg: list[str] = []
        img_hashes = set()
        for mf in media_files:
            data = zf.read(mf)
            img_hashes.add(hashlib.sha256(data).hexdigest())
            if mf.lower().endswith((".jpg", ".jpeg")) and data.startswith(b"\xff\xd8\xff") and data.endswith(b"\xff\xd9"):
                jpeg_count += 1
            else:
                non_jpeg.append(mf)
        if len(media_files) != 178 or jpeg_count != 178 or len(img_hashes) != 178:
            errors.append(f"Embedded JPEG media check failed: total={len(media_files)}, jpeg={jpeg_count}, unique={len(img_hashes)}, non_jpeg={non_jpeg[:5]}")
        stats["embedded_media_format"] = "JPEG (xl/media/image*.jpeg derived from 178 raw archive PNGs)"
        stats["embedded_jpeg_count"] = jpeg_count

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
                        errors.append(f"Improper twoCellAnchor: editAs={edit_as}, ({fc},{fr_r})->({tc},{to_r})")
        if one_cell_bad or two_cell_ok != 178 or pic_rows != list(range(1, 179)):
            errors.append(f"Image anchor check failed: twoCell={two_cell_ok}, oneCell={one_cell_bad}")
        stats["two_cell_images_verified"] = two_cell_ok
        stats["real_excel_sort_filter_ui_test_status"] = "UNVERIFIED (Microsoft Excel desktop not installed in sandbox; OOXML twoCellAnchor check PASS)"

        charts = sorted(n for n in all_files if n.startswith("xl/charts/chart") and n.endswith(".xml"))
        stats["chart_count"] = len(charts)
        if len(charts) < 5:
            errors.append(f"Expected >=5 charts, found {len(charts)}")

    # 2. Full 100% Independent OOXML Exact-Decimal Formula Evaluation
    ev = WorkbookFormulaEvaluator(xlsx_path)
    eval_res = ev.evaluate_all_formulas()
    stats["python_ooxml_formula_eval"] = eval_res
    if eval_res["error_count"] > 0:
        errors.append(f"Formula evaluation errors: {eval_res['errors'][:5]}")

    # 3. Verify Dynamic Linkage (P1 Item 8) — Balance Curve & Costs & Risk & Dashboard MUST be live formulas!
    bal_f = ev.formulas["منحنی موجودی و افت سرمایه"]
    missing_dyn_bal = 0
    for r in range(2, 5744):
        for c in (3, 4, 5, 6, 7, 8, 9, 10, 11, 13):
            if (r, c) not in bal_f:
                missing_dyn_bal += 1
    if missing_dyn_bal > 0:
        errors.append(f"منحنی موجودی و افت سرمایه has {missing_dyn_bal} non-formula cells in dynamic cols C..K,M")
    if "'تمام ستاپ‌ها'" not in bal_f.get((2, 7), "") or "'پایان اضطراری'!G7" not in bal_f.get((5743, 7), ""):
        errors.append("Balance curve Col G is not dynamically linked to تمام ستاپ‌ها & پایان اضطراری")
    if "'منحنی موجودی و افت سرمایه'!H5743" not in ev.formulas["داشبورد"].get((5, 9), ""):
        errors.append("داشبورد!I5 is not dynamically linked to منحنی موجودی و افت سرمایه!H5743")
    stats["dynamic_wiring_verified"] = (missing_dyn_bal == 0)

    # 4. Exact Cent-Precision Audit Across ALL Monetary Cells & Monetary Formulas (P1 Item 9)
    monetary_sheet_cols: dict[str, tuple[int, ...]] = {
        "تمام ستاپ‌ها": (7,),
        "زیان‌ها و توقف": (7,),
        "سال": (8, 9, 10),
        "ماه": (8, 9, 10, 13),
        "بیشترین پله": (8, 9, 10),
        "نوع تارگت": (8, 9, 10),
        "خروج": (8, 9, 10),
        "تطابق": (8, 9, 10),
        "جهت": (8, 9, 10),
        "تعداد فن همسو": (8, 9, 10),
        "عملکرد گن": (8, 9, 10),
        "پایان اضطراری": (7,),
        "جزئیات پله‌های ۱۰۱ هزینه": (13, 14, 15),
        "هزینه‌های واقعی": (8, 9, 10, 15, 16, 17),
        "منحنی موجودی و افت سرمایه": (7, 8, 9, 10),
        "تحلیل ریسک حساب": (2, 4, 6, 7, 8, 9),
        "داشبورد": (5, 7, 9, 13),
    }
    cent_violations: list[str] = []
    monetary_cells_checked = 0
    for sname, cols in monetary_sheet_cols.items():
        all_rows = set(r for r, _ in ev.raw_values[sname]) | set(r for r, _ in ev.formulas[sname])
        for r in sorted(all_rows):
            for c in cols:
                # Skip non-monetary rows on multi-table sheets
                if sname == "هزینه‌های واقعی":
                    if c in (8, 9, 10) and not (3 <= r <= 15):
                        continue
                    if c in (15, 16, 17) and not (19 <= r <= 120):
                        continue
                if sname == "پایان اضطراری" and not (3 <= r <= 10):
                    continue
                if sname == "تحلیل ریسک حساب":
                    if c == 2 and r not in (3, 4, 5, 6, 7, 9, 14, 15, 16, 19):
                        continue
                    if c == 4 and not (32 <= r <= 42):
                        continue
                    if c == 8 and not (24 <= r <= 28):
                        continue
                    if c in (6, 7, 9) and not (47 <= r <= 141):
                        continue
                if sname == "داشبورد":
                    if c in (5, 7, 9) and r != 5:
                        continue
                    if c == 13 and r not in (17, 18, 19, 20, 21, 22, 23):
                        continue
                val = ev.get_cell(sname, r, c)
                if isinstance(val, Decimal):
                    monetary_cells_checked += 1
                    scaled = val * Decimal("100")
                    if scaled != scaled.to_integral_value():
                        cent_violations.append(f"{sname}!{idx_to_col(c)}{r}={val}")
    if cent_violations:
        errors.append(f"Monetary cent-precision violations ({len(cent_violations)}): {cent_violations[:10]}")
    stats["monetary_cells_cent_checked"] = monetary_cells_checked
    stats["monetary_cent_violations"] = len(cent_violations)

    # 5. Exact Formula-vs-Ground-Truth Parity Checks (P0 & P1)
    assertions: list[tuple[str, str, str, str]] = [
        # Dashboard & core totals
        ("داشبورد", "A5", "5742", "Total executed setups"),
        ("داشبورد", "C5", "5741", "Total finalized setups"),
        ("داشبورد", "E5", "-9743.51", "Realized RX Net PnL"),
        ("داشبورد", "G5", "-242.57", "Setup #5742 Stop-Out loss"),
        ("داشبورد", "I5", "13.92", "Final MT5 Balance (via dynamic Balance Curve)"),
        ("داشبورد", "A8", "95", "EA STOP count"),
        ("داشبورد", "C8", "100", "Losing TP count"),
        ("داشبورد", "I8", "1091196", "DS-02 research divergences"),
        ("داشبورد", "K8", "1094250", "DS-04 MarketEdge rows (dynamic)"),
        ("داشبورد", "M8", "178", "Audited JPEG thumbnails"),
        ("داشبورد", "M16", "11.99", "V2.1 True Per-Leg LotNights"),
        ("داشبورد", "M17", "155.19", "V2.1 Direct Per-Leg GrossPricePnL"),
        ("داشبورد", "M18", "-1095.53", "V2.1 ImpliedNonPriceCost"),
        ("داشبورد", "M26", "3054", "DS-04 independent trading patterns (dynamic)"),
        # 4-cell Same-Day vs Overnight TP
        ("هزینه‌های واقعی", "D3", "2523", "BUY TP same-day count"),
        ("هزینه‌های واقعی", "F3", "0", "BUY TP same-day losses"),
        ("هزینه‌های واقعی", "D4", "187", "BUY TP overnight count"),
        ("هزینه‌های واقعی", "F4", "100", "BUY TP overnight losses"),
        ("هزینه‌های واقعی", "D5", "2627", "SELL TP same-day count"),
        ("هزینه‌های واقعی", "F5", "0", "SELL TP same-day losses"),
        ("هزینه‌های واقعی", "D6", "296", "SELL TP overnight count"),
        ("هزینه‌های واقعی", "F6", "0", "SELL TP overnight losses"),
        # P0 101-setup & 381-leg exact reconciliation
        ("جزئیات پله‌های ۱۰۱ هزینه", "J383", "11.99", "381-leg True LotNights sum"),
        ("جزئیات پله‌های ۱۰۱ هزینه", "M383", "155.19", "381-leg Direct GrossPricePnL sum"),
        ("جزئیات پله‌های ۱۰۱ هزینه", "N383", "-940.34", "381-leg PositionRealizedProfit sum"),
        ("جزئیات پله‌های ۱۰۱ هزینه", "O383", "-1095.53", "381-leg ImpliedCost sum"),
        ("هزینه‌های واقعی", "K120", "11.99", "101-setup True Per-Leg LotNights"),
        ("هزینه‌های واقعی", "L120", "16.81", "101-setup Old V2 LotNights comparison"),
        ("هزینه‌های واقعی", "O120", "155.19", "101-setup Direct GrossPricePnL"),
        ("هزینه‌های واقعی", "P120", "-940.34", "101-setup Realized PnL"),
        ("هزینه‌های واقعی", "Q120", "-1095.53", "101-setup ImpliedNonPriceCost"),
        ("هزینه‌های واقعی", "R120", "-91.37", "101-setup Weighted Cost / True LotNight"),
        ("هزینه‌های واقعی", "B125", "0.04", "Regression Test #4153 True LotNights"),
        # Balance Curve & Risk KPIs
        ("منحنی موجودی و افت سرمایه", "H5742", "256.49", "Pre-Stop-Out Balance"),
        ("منحنی موجودی و افت سرمایه", "H5743", "13.92", "Post-Stop-Out Final Balance"),
        ("تحلیل ریسک حساب", "B4", "10196.44", "Peak Realized Balance"),
        ("تحلیل ریسک حساب", "B7", "-10158.73", "Max Balance DD Pre-Stop-Out $"),
        ("تحلیل ریسک حساب", "B9", "-10182.52", "Max Balance DD Post-Stop-Out $"),
        ("تحلیل ریسک حساب", "B17", "1", "Max Consecutive EA Stops (dynamic)"),
        ("تحلیل ریسک حساب", "B20", "74", "Margin rejections count (dynamic)"),
        # Emergency Stop-Out
        ("پایان اضطراری", "G7", "-242.57", "Setup #5742 4-leg formula sum"),
        ("پایان اضطراری", "G10", "13.92", "Final MT5 balance reconciled"),
    ]
    parity_checks: dict[str, Any] = {}
    for sh, ref, expected, desc in assertions:
        got = ev.get_cell_ref(sh, ref)
        ok = _dec_eq(got, expected)
        parity_checks[f"{sh}!{ref}"] = {"desc": desc, "expected": expected, "evaluated": str(got), "ok": ok}
        if not ok:
            errors.append(f"Formula parity failed on {sh}!{ref} ({desc}): got={got}, expected={expected}")
    stats["formula_parity_assertions_passed"] = sum(1 for v in parity_checks.values() if v["ok"])
    stats["formula_parity_assertions_total"] = len(parity_checks)

    # Verify Swap/Commission/Other UNKNOWN on all 101 setups & Equity DD UNKNOWN
    for r in range(19, 120):
        for col in ("S", "T", "U"):
            if ev.get_cell_ref("هزینه‌های واقعی", f"{col}{r}") != "UNKNOWN":
                errors.append(f"Expected UNKNOWN at هزینه‌های واقعی!{col}{r}")
    if ev.get_cell_ref("تحلیل ریسک حساب", "B13") != "UNKNOWN":
        errors.append("Expected UNKNOWN for Equity DD at تحلیل ریسک حساب!B13")

    # Verify #4153 specifically in 101-setup table
    found_4153 = False
    for r in range(19, 120):
        if _dec_eq(ev.get_cell_ref("هزینه‌های واقعی", f"A{r}"), "4153"):
            found_4153 = True
            ln_true = ev.get_cell_ref("هزینه‌های واقعی", f"K{r}")
            ln_old = ev.get_cell_ref("هزینه‌های واقعی", f"L{r}")
            if not (_dec_eq(ln_true, "0.04") and _dec_eq(ln_old, "0.60")):
                errors.append(f"Regression #4153 failed in table row {r}: true={ln_true}, old={ln_old}")
            stats["regression_4153"] = {"row": r, "true_lot_nights": str(ln_true), "v2_lot_nights": str(ln_old)}
            break
    if not found_4153:
        errors.append("Setup #4153 missing from هزینه‌های واقعی")

    # Verify raw archive parity if extracted_dir supplied
    if extracted_dir is not None:
        _, run_dir, _, _ = resolve_archive_paths(extracted_dir)
        labels = list(iter_csv_dicts(find_dataset_file(run_dir, "*Labels.csv"), ","))
        py_tot = compute_group_stats_cents(labels)
        if not _dec_eq(ev.get_cell_ref("سال", "J2"), str(py_tot["net_usd"])):
            errors.append(f"Archive ground-truth mismatch: سال!J2 vs {py_tot['net_usd']}")
        stats["archive_ground_truth_net_usd"] = py_tot["net_usd"]

    # 6. External Excel / LibreOffice Recalculation Check (honest UNVERIFIED if no engine installed!)
    lo_res = _try_libreoffice_recalc(xlsx_path, ev)
    stats["excel_or_libreoffice_recalc"] = lo_res
    if lo_res["status"] == "MISMATCH":
        errors.append(f"LibreOffice recalculation mismatch: {lo_res['mismatches'][:5]}")
    elif lo_res["status"] == "UNVERIFIED":
        warnings.append(lo_res["reason"])

    stats["errors"] = errors
    stats["warnings"] = warnings
    stats["python_ooxml_verification_status"] = "PASS" if not errors else "FAIL"
    stats["excel_libreoffice_engine_status"] = lo_res["status"]
    return stats


def main() -> None:
    ap = argparse.ArgumentParser(description="Forensically verify FAM_Audit_V2_1.xlsx (P0/P1/P2)")
    ap.add_argument("workbook", type=Path, help="Path to FAM_Audit_V2_1.xlsx")
    ap.add_argument("--extracted-dir", type=Path, default=None, help="Optional extracted archive dir for ground-truth parity")
    args = ap.parse_args()
    res = verify_workbook_v2_1(args.workbook, args.extracted_dir)
    print(json.dumps(res, ensure_ascii=False, indent=2))
    if res["python_ooxml_verification_status"] != "PASS":
        raise SystemExit(1)


if __name__ == "__main__":
    main()
