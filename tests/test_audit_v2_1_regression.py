"""Regression & forensic test suite for FAM 2.3.3 Audit Workbook V2.1 (P0/P1/P2).

Covers all 11 independent audit findings against V2 (3eaf041):
- P0.1: Independent per-leg LotNights using each leg's actual OpenTime vs setup CloseTime.
- P0.2: Setup #4153 regression test (0.04 true calendar LotNights vs V2's 0.60).
- P0.3: Reproduction of exact 44/101 discrepant setups and 11.99 vs 16.81 total LotNights.
- P0.4: Removal of premature Weighted Average Entry rounding; exact Decimal per-leg GrossPricePnL.
- P0.5: Root-cause reconciliation of 155.19 (exact direct) vs 155.31 (V2 Excel) vs 155.21 (V2 PyFloat).
- P0.6: Explicit UNKNOWN status for Swap, Commission, and unproven cost components (+ Equity DD).
- P1.7: 100% OOXML exact-Decimal formula evaluation (64,201 formulas, 0 errors) and honest UNVERIFIED
        reporting when real Microsoft Excel / LibreOffice is unavailable.
- P1.8: Dynamic formula linkage across تمام ستاپ‌ها -> منحنی موجودی -> تحلیل ریسک -> داشبورد
        verified by live +$100.00 mutation propagation.
- P1.9: Exact integer-cent precision verified across all 31,481 monetary cells/formulas (0 violations).
- P2.10: Embedded workbook images verified as 178 valid JPEG files (xl/media/image*.jpeg) + fixed docs.
- P2.11: 178/178 OOXML twoCellAnchor checks PASS + honest UNVERIFIED status for real Excel UI test.
- Immutability: Preserved SHA256 verification of MQ5 deliverable, V1 FAM_Audit.xlsx, and V2 FAM_Audit_V2.xlsx.
"""
from __future__ import annotations

import hashlib
import shutil
import sys
import unittest
import zipfile
from decimal import Decimal
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
REPORT_DIR = REPO_ROOT / "reports" / "FAM_2.3.3_2014-2025"
if str(REPORT_DIR) not in sys.path:
    sys.path.insert(0, str(REPORT_DIR))

from v2_1_costs import compute_setup_per_leg_costs  # noqa: E402
from v2_1_formula_eval import WorkbookFormulaEvaluator  # noqa: E402
from v2_1_verify_workbook import verify_workbook_v2_1  # noqa: E402

V2_1_XLSX = REPORT_DIR / "FAM_Audit_V2_1.xlsx"
V2_XLSX = REPORT_DIR / "FAM_Audit_V2.xlsx"
V1_XLSX = REPORT_DIR / "FAM_Audit.xlsx"
MQ5_FILE = REPO_ROOT / "deliverables" / "FAM_v9_243_phase_2_3_3_exact_pattern_integrity.mq5"
README_MD = REPORT_DIR / "README.md"
REPORT_MD = REPORT_DIR / "V2_1_DISCREPANCY_REPORT.md"


class TestAuditV21Regression(unittest.TestCase):
    """Comprehensive automated verification for Audit Workbook V2.1."""

    @classmethod
    def setUpClass(cls) -> None:
        cls.v2_1_ver = verify_workbook_v2_1(V2_1_XLSX)
        cls.ev_v2_1 = WorkbookFormulaEvaluator(V2_1_XLSX)
        cls.ev_v2_1.evaluate_all_formulas()
        cls.ev_v2 = WorkbookFormulaEvaluator(V2_XLSX)
        cls.ev_v2.evaluate_all_formulas()

    # ------------------------------------------------------------------
    # P0.1 & P0.2: Unit Regression Test for Setup #4153 (0.04 vs 0.60)
    # ------------------------------------------------------------------
    def test_p0_01_setup_4153_per_leg_unit_regression(self) -> None:
        """Setup #4153 must yield exactly 0.04 true LotNights (vs V2's 0.60) and exact per-leg GrossPricePnL."""
        legs_4153 = [
            {"StepNo": "1", "PositionID": "29152", "OpenTime": "2023.04.06 19:58:01", "FillPrice": "2006.71", "PositionRealizedProfit": "-9.17"},
            {"StepNo": "2", "PositionID": "29153", "OpenTime": "2023.04.10 01:06:00", "FillPrice": "1997.95", "PositionRealizedProfit": "1.30"},
            {"StepNo": "3", "PositionID": "29154", "OpenTime": "2023.04.10 01:06:00", "FillPrice": "1997.95", "PositionRealizedProfit": "1.95"},
            {"StepNo": "4", "PositionID": "29155", "OpenTime": "2023.04.10 01:06:00", "FillPrice": "1997.95", "PositionRealizedProfit": "2.60"},
            {"StepNo": "5", "PositionID": "29156", "OpenTime": "2023.04.10 01:06:00", "FillPrice": "1997.95", "PositionRealizedProfit": "3.25"},
        ]
        setup_rec, leg_recs = compute_setup_per_leg_costs(
            setup_id=4153,
            side="BUY",
            final_event="TP",
            target_type="TP1",
            max_step=5,
            step1_open_time="2023.04.06 19:58:01",
            close_time="2023.04.10 01:07:48",
            close_price_str="1998.61",
            final_profit_str="-0.07",
            legs=legs_4153,
        )
        self.assertEqual(len(leg_recs), 5)
        self.assertEqual([lg["leg_calendar_nights"] for lg in leg_recs], [4, 0, 0, 0, 0])
        self.assertEqual(
            [lg["leg_lot_nights_dec"] for lg in leg_recs],
            [Decimal("0.04"), Decimal("0.00"), Decimal("0.00"), Decimal("0.00"), Decimal("0.00")],
        )
        self.assertEqual(setup_rec["true_lot_nights_dec"], Decimal("0.04"))
        self.assertEqual(setup_rec["v2_lot_nights_dec"], Decimal("0.60"))
        self.assertEqual(setup_rec["lot_nights_delta_dec"], Decimal("-0.56"))
        self.assertEqual(setup_rec["direct_gross_pnl_dec"], Decimal("1.14"))
        self.assertEqual(setup_rec["realized_pnl_dec"], Decimal("-0.07"))
        self.assertEqual(setup_rec["pos_realized_sum_dec"], Decimal("-0.07"))
        self.assertEqual(setup_rec["implied_cost_dec"], Decimal("-1.21"))
        self.assertEqual(setup_rec["swap"], "UNKNOWN")
        self.assertEqual(setup_rec["commission"], "UNKNOWN")
        self.assertEqual(setup_rec["other_costs"], "UNKNOWN")

    # ------------------------------------------------------------------
    # P0.2 & P0.3: Workbook-wide 44/101 LotNights & 11.99 vs 16.81
    # ------------------------------------------------------------------
    def test_p0_02_workbook_lot_nights_44_of_101_and_4153(self) -> None:
        """All 101 setups (381 legs) in FAM_Audit_V2_1.xlsx reproduce 44/101 diffs, 11.99 vs 16.81, and #4153=0.04."""
        ev = self.ev_v2_1
        # Sheet 29 totals (381 legs)
        self.assertEqual(ev.get_cell_ref("جزئیات پله‌های ۱۰۱ هزینه", "J383"), Decimal("11.99"))
        self.assertEqual(ev.get_cell_ref("جزئیات پله‌های ۱۰۱ هزینه", "M383"), Decimal("155.19"))
        self.assertEqual(ev.get_cell_ref("جزئیات پله‌های ۱۰۱ هزینه", "N383"), Decimal("-940.34"))
        self.assertEqual(ev.get_cell_ref("جزئیات پله‌های ۱۰۱ هزینه", "O383"), Decimal("-1095.53"))

        # Sheet 30 totals & count of discrepant setups
        self.assertEqual(ev.get_cell_ref("هزینه‌های واقعی", "K120"), Decimal("11.99"))
        self.assertEqual(ev.get_cell_ref("هزینه‌های واقعی", "L120"), Decimal("16.81"))
        self.assertEqual(ev.get_cell_ref("هزینه‌های واقعی", "B125"), Decimal("0.04"))

        diff_setups = []
        ln_4153 = None
        for r in range(19, 120):
            sid = int(ev.get_cell("هزینه‌های واقعی", r, 1))
            true_ln = ev.get_cell("هزینه‌های واقعی", r, 11)
            old_ln = ev.get_cell("هزینه‌های واقعی", r, 12)
            if true_ln != old_ln:
                diff_setups.append(sid)
            if sid == 4153:
                ln_4153 = (true_ln, old_ln)
        self.assertEqual(len(diff_setups), 44)
        self.assertEqual(ln_4153, (Decimal("0.04"), Decimal("0.60")))
        self.assertEqual(ev.get_cell_ref("هزینه‌های واقعی", "R120"), Decimal("-91.37"))

    # ------------------------------------------------------------------
    # P0.4 & P0.5: Exact 155.19 vs 155.31 (V2 Excel) vs 155.21 (V2 PyFloat)
    # ------------------------------------------------------------------
    def test_p0_03_gross_price_pnl_triangle_reconciliation(self) -> None:
        """Reconciles V2.1 direct per-leg 155.19 against V2 Excel XML 155.31 (+0.12) and V2 PyFloat 155.21 (+0.02)."""
        # Direct V2.1 exact Decimal value from 381 legs
        self.assertEqual(self.ev_v2_1.get_cell_ref("هزینه‌های واقعی", "O120"), Decimal("155.19"))
        self.assertEqual(self.ev_v2_1.get_cell_ref("هزینه‌های واقعی", "P120"), Decimal("-940.34"))
        self.assertEqual(self.ev_v2_1.get_cell_ref("هزینه‌های واقعی", "Q120"), Decimal("-1095.53"))
        self.assertEqual(self.ev_v2_1.get_cell_ref("داشبورد", "M17"), Decimal("155.19"))
        self.assertEqual(self.ev_v2_1.get_cell_ref("داشبورد", "M18"), Decimal("-1095.53"))

        # Confirm untouched V2 workbook XML evaluated directly to 155.31 / -1095.65
        self.assertEqual(self.ev_v2.get_cell_ref("هزینه‌های واقعی", "N120"), Decimal("155.31"))
        self.assertEqual(self.ev_v2.get_cell_ref("هزینه‌های واقعی", "O120"), Decimal("-940.34"))
        self.assertEqual(self.ev_v2.get_cell_ref("هزینه‌های واقعی", "P120"), Decimal("-1095.65"))

        # Reconstruct exact row-by-row deltas from V2's 3-dec rounded K vs V2.1 exact direct per-leg
        v2_1_by_sid = {
            int(self.ev_v2_1.get_cell("هزینه‌های واقعی", r, 1)): self.ev_v2_1.get_cell("هزینه‌های واقعی", r, 15)
            for r in range(19, 120)
        }
        excel_diffs = []
        pyfloat_sum = Decimal("0.00")
        pyfloat_diffs = []
        for r in range(19, 120):
            sid = int(self.ev_v2.get_cell("هزینه‌های واقعی", r, 1))
            side = str(self.ev_v2.get_cell("هزینه‌های واقعی", r, 2))
            lot_v2 = float(self.ev_v2.get_cell("هزینه‌های واقعی", r, 10))
            k_v2 = float(self.ev_v2.get_cell("هزینه‌های واقعی", r, 11))
            exit_v2 = float(self.ev_v2.get_cell("هزینه‌های واقعی", r, 12))
            g_excel = self.ev_v2.get_cell("هزینه‌های واقعی", r, 14)
            sign = 1.0 if side == "BUY" else -1.0
            g_pyflt = Decimal(f"{round(lot_v2 * 100.0 * round((exit_v2 - k_v2) * sign, 3), 2):.2f}")
            pyfloat_sum += g_pyflt
            if g_excel != v2_1_by_sid[sid]:
                excel_diffs.append(sid)
            if g_pyflt != v2_1_by_sid[sid]:
                pyfloat_diffs.append(sid)
        self.assertEqual(len(excel_diffs), 12)
        self.assertEqual(pyfloat_sum, Decimal("155.21"))
        self.assertEqual(len(pyfloat_diffs), 16)

    # ------------------------------------------------------------------
    # P0.6: Explicit UNKNOWN for Swap, Commission, Unproven Costs & Equity DD
    # ------------------------------------------------------------------
    def test_p0_04_unproven_costs_and_equity_dd_explicitly_unknown(self) -> None:
        ev = self.ev_v2_1
        for r in range(19, 121):
            for col in ("S", "T", "U"):
                self.assertEqual(ev.get_cell_ref("هزینه‌های واقعی", f"{col}{r}"), "UNKNOWN")
        for r in range(2, 384):
            for col in ("P", "Q"):
                self.assertEqual(ev.get_cell_ref("جزئیات پله‌های ۱۰۱ هزینه", f"{col}{r}"), "UNKNOWN")
        self.assertEqual(ev.get_cell_ref("تحلیل ریسک حساب", "B13"), "UNKNOWN")
        self.assertEqual(ev.get_cell_ref("داشبورد", "G8"), "UNKNOWN")

    # ------------------------------------------------------------------
    # P1.7 & P1.9: Full OOXML Formula Eval + Honest Engine Status + Cent Precision
    # ------------------------------------------------------------------
    def test_p1_01_full_formula_verification_and_cent_precision(self) -> None:
        v = self.v2_1_ver
        self.assertEqual(v["python_ooxml_verification_status"], "PASS")
        self.assertEqual(v["errors"], [])
        self.assertEqual(v["sheet_count"], 34)
        self.assertEqual(v["python_ooxml_formula_eval"]["total_formulas_evaluated"], 64201)
        self.assertEqual(v["python_ooxml_formula_eval"]["error_count"], 0)
        self.assertEqual(v["monetary_cent_violations"], 0)
        self.assertGreaterEqual(v["monetary_cells_cent_checked"], 31000)
        self.assertEqual(v["formula_parity_assertions_passed"], v["formula_parity_assertions_total"])

        # Honest Excel / LibreOffice recalculation status declaration
        has_lo = bool(shutil.which("soffice") or shutil.which("libreoffice"))
        if has_lo:
            self.assertEqual(v["excel_libreoffice_engine_status"], "VERIFIED_LIBREOFFICE")
        else:
            self.assertEqual(v["excel_libreoffice_engine_status"], "UNVERIFIED")

    # ------------------------------------------------------------------
    # P1.8: Live Dynamic Propagation Mutation Test
    # ------------------------------------------------------------------
    def test_p1_02_dynamic_linkage_live_mutation_propagation(self) -> None:
        """Mutating تمام ستاپ‌ها!G2 by +$100.00 must propagate dynamically to Balance Curve, Risk, Year, and Dashboard."""
        ev_mut = WorkbookFormulaEvaluator(V2_1_XLSX)
        orig_g2 = ev_mut.raw_values["تمام ستاپ‌ها"][(2, 7)]
        ev_mut.raw_values["تمام ستاپ‌ها"][(2, 7)] = orig_g2 + Decimal("100.00")
        ev_mut.evaluate_all_formulas()

        self.assertEqual(ev_mut.get_cell_ref("سال", "J2"), Decimal("-9643.51"))
        self.assertEqual(ev_mut.get_cell_ref("داشبورد", "E5"), Decimal("-9643.51"))
        self.assertEqual(ev_mut.get_cell_ref("منحنی موجودی و افت سرمایه", "H5742"), Decimal("356.49"))
        self.assertEqual(ev_mut.get_cell_ref("منحنی موجودی و افت سرمایه", "H5743"), Decimal("113.92"))
        self.assertEqual(ev_mut.get_cell_ref("تحلیل ریسک حساب", "B5"), Decimal("356.49"))
        self.assertEqual(ev_mut.get_cell_ref("تحلیل ریسک حساب", "B6"), Decimal("113.92"))
        self.assertEqual(ev_mut.get_cell_ref("داشبورد", "I5"), Decimal("113.92"))

    # ------------------------------------------------------------------
    # P2.10 & P2.11: 178 Embedded JPEGs + TwoCellAnchor + Accurate Docs
    # ------------------------------------------------------------------
    def test_p2_01_embedded_images_are_178_jpegs_and_docs_corrected(self) -> None:
        v = self.v2_1_ver
        self.assertEqual(v["embedded_jpeg_count"], 178)
        self.assertEqual(v["two_cell_images_verified"], 178)
        self.assertIn("UNVERIFIED", v["real_excel_sort_filter_ui_test_status"])

        with zipfile.ZipFile(V2_1_XLSX, "r") as zf:
            media = sorted(n for n in zf.namelist() if n.startswith("xl/media/"))
            self.assertEqual(len(media), 178)
            for mf in media:
                self.assertTrue(mf.endswith(".jpeg"), f"Expected .jpeg media, got {mf}")
                blob = zf.read(mf)
                self.assertTrue(blob.startswith(b"\xff\xd8\xff") and blob.endswith(b"\xff\xd9"))

        readme_txt = README_MD.read_text(encoding="utf-8")
        report_txt = REPORT_MD.read_text(encoding="utf-8")
        self.assertIn("JPEG", readme_txt)
        self.assertIn("UNVERIFIED", readme_txt)
        self.assertIn("JPEG", report_txt)
        self.assertIn("UNVERIFIED", report_txt)
        self.assertIn("4153", report_txt)

    # ------------------------------------------------------------------
    # Immutability Guard: MQ5, V1, and V2 untouched!
    # ------------------------------------------------------------------
    def test_immutability_of_mq5_v1_and_v2_baselines(self) -> None:
        expected = {
            MQ5_FILE: "404395df322edca8c21ad70188f13cb0bec0f306181acc1ff140bdc94b374692",
            V1_XLSX: "1ec85f793bc484bde2211f59c8bce6ff3b816269e40ad657ceb36dc9c54a632e",
            V2_XLSX: "0739a1370caa054ce6ef7cb93bf90eafd25216ca6b650c4d8fabafc4700195c3",
        }
        for path, exp_sha in expected.items():
            got = hashlib.sha256(path.read_bytes()).hexdigest()
            self.assertEqual(got, exp_sha, f"Baseline file unexpectedly modified: {path}")


if __name__ == "__main__":
    unittest.main()
