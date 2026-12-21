"""One-command reproducible builder for FAM_Audit_V2_1.xlsx (P0/P1/P2 Hardened Release).

Usage:
    python build_v2_1.py --extracted-dir /path/to/out --output FAM_Audit_V2_1.xlsx
"""
from __future__ import annotations

import argparse
import json
import shutil
import tempfile
import time
from collections import defaultdict
from pathlib import Path

from v2_1_build_workbook import build_workbook_v2_1
from v2_1_costs import analyze_real_costs_v2_1
from v2_1_verify_workbook import verify_workbook_v2_1
from v2_common import (
    find_dataset_file,
    iter_csv_dicts,
    parse_journal_single_pass,
    resolve_archive_paths,
)
from v2_photos import audit_screenshots
from v2_risk_costs_indicators import (
    analyze_account_risk,
    analyze_entry_indicators,
)
from v2_stream_datasets import run_all_streaming


def main() -> None:
    ap = argparse.ArgumentParser(description="Reproduce FAM 2.3.3 Audit Workbook V2.1 from extracted MT5 archive.")
    ap.add_argument("--extracted-dir", type=Path, required=True, help="Directory containing extracted Files/20261221.log and Files/FAM_Runs/...")
    ap.add_argument("--output", type=Path, default=Path("FAM_Audit_V2_1.xlsx"), help="Output Excel workbook path")
    ap.add_argument("--summary-json", type=Path, default=None, help="Optional JSON summary output path")
    args = ap.parse_args()

    t0 = time.monotonic()
    root, run_dir, log_path, manifest = resolve_archive_paths(args.extracted_dir)
    print(f"[1/7] Resolved run: {manifest['run_id']} | log={log_path.name}")

    labels = list(iter_csv_dicts(find_dataset_file(run_dir, "*Labels.csv"), ","))
    labels_by_sid = {r["SetupID"]: r for r in labels}

    signals_all = list(iter_csv_dicts(find_dataset_file(run_dir, "*TradingDivergenceSignals.csv"), ";"))
    sigs_exec = {r["SetupID"]: r for r in signals_all if r["WasExecuted"] == "1"}

    features_by_sid = {
        r["SetupID"]: r for r in iter_csv_dicts(find_dataset_file(run_dir, "RX_*_Features.csv"), ",")
    }

    gann_by_sid: dict[str, dict[str, dict[str, str]]] = defaultdict(dict)
    for r in iter_csv_dicts(find_dataset_file(run_dir, "*GannSignal.csv"), ";"):
        if r["SetupID"] in labels_by_sid:
            gann_by_sid[r["SetupID"]][r["Timeframe"]] = r

    ds06_by_sid: dict[str, list[dict[str, str]]] = defaultdict(list)
    for r in iter_csv_dicts(find_dataset_file(run_dir, "PositionOpenDataset_*.csv"), ","):
        ds06_by_sid[r["SetupID"]].append(r)

    ds07_by_sid: dict[str, list[dict[str, str]]] = defaultdict(list)
    for r in iter_csv_dicts(find_dataset_file(run_dir, "StepPlacementResearch_*.csv"), ","):
        ds07_by_sid[r["SetupID"]].append(r)

    print(f"[2/7] Core CSVs loaded: labels={len(labels):,}, signals={len(signals_all):,}, DS-06/07 legs={sum(len(v) for v in ds07_by_sid.values()):,}")

    t_j = time.monotonic()
    journal = parse_journal_single_pass(log_path)
    print(
        f"[3/7] Journal single-pass done in {time.monotonic() - t_j:.1f}s: "
        f"shots={len(journal['screenshots'])}, margin_err={len(journal['margin_rejections'])}, "
        f"stop_out={len(journal['stop_out_events'])}, s5715_lines={len(journal['setup_5715_timeline'])}"
    )

    t_s = time.monotonic()
    stream_data = run_all_streaming(run_dir, manifest)
    print(
        f"[4/7] Streaming datasets done in {time.monotonic() - t_s:.1f}s: "
        f"DS-02={stream_data['ds02']['total_rows']:,}, DS-04={stream_data['ds04']['total_rows']:,}"
    )

    # V2.1 Exact Per-Leg Costs + Risk + Entry-Time Indicators
    costs_data = analyze_real_costs_v2_1(labels, sigs_exec, ds06_by_sid, ds07_by_sid, journal)
    if costs_data["ds06_07_mismatches"]:
        raise RuntimeError(f"DS-06 vs DS-07 mismatch detected: {costs_data['ds06_07_mismatches'][:5]}")
    risk_data = analyze_account_risk(labels, features_by_sid, sigs_exec, journal)
    ind_data = analyze_entry_indicators(labels, features_by_sid, sigs_exec, gann_by_sid)
    rec = costs_data["reconciliation"]
    print(
        f"[5/7] V2.1 Analytics ready: 101 setups / {rec['legs_count']} legs | "
        f"True LotNights={rec['true_lot_nights']} (vs V2 {rec['v2_lot_nights']}, {rec['lot_nights_discrepant_setups']} diffs) | "
        f"Direct GrossPricePnL={rec['direct_gross_pnl']} | ImpliedCost={rec['implied_non_price_cost']}"
    )

    tmp_dir = Path(tempfile.mkdtemp(prefix="fam_audit_v2_1_thumbs_"))
    try:
        photos = audit_screenshots(root, tmp_dir, labels_by_sid, features_by_sid, sigs_exec, gann_by_sid, journal)
        print(f"[6/7] Audited {len(photos)} raw PNG screenshots -> 178 JPEG thumbnails; building {args.output} ...")
        build_workbook_v2_1(
            out_xlsx=args.output,
            root=root,
            run_dir=run_dir,
            manifest=manifest,
            labels=labels,
            signals_all=signals_all,
            sigs_exec=sigs_exec,
            features_by_sid=features_by_sid,
            gann_by_sid=gann_by_sid,
            journal=journal,
            photos=photos,
            stream_data=stream_data,
            costs_data=costs_data,
            risk_data=risk_data,
            ind_data=ind_data,
        )
    finally:
        shutil.rmtree(tmp_dir, ignore_errors=True)

    ver = verify_workbook_v2_1(args.output, args.extracted_dir)
    fe = ver["python_ooxml_formula_eval"]
    print(
        f"[7/7] Python OOXML Verification: {ver['python_ooxml_verification_status']} | "
        f"Excel/LibreOffice Engine: {ver['excel_libreoffice_engine_status']} | "
        f"sheets={ver['sheet_count']} | formulas_evaluated={fe['total_formulas_evaluated']:,} (errors={fe['error_count']}) | "
        f"cent_checked={ver['monetary_cells_cent_checked']:,} (violations={ver['monetary_cent_violations']}) | "
        f"JPEG_twoCell_imgs={ver['embedded_jpeg_count']} | charts={ver['chart_count']} | "
        f"size={ver['file_size_bytes']:,} B | SHA256={ver['sha256']} | total={time.monotonic() - t0:.1f}s"
    )
    if ver["errors"]:
        print("VERIFICATION ERRORS:", ver["errors"])
        raise SystemExit(1)

    if args.summary_json is not None:
        args.summary_json.write_text(
            json.dumps(
                {
                    "verification": ver,
                    "costs_reconciliation": costs_data["reconciliation"],
                    "lot_nights_discrepancy_list": costs_data["lot_nights_discrepancy_list"],
                    "gross_pnl_discrepancy_list": costs_data["gross_pnl_discrepancy_list"],
                },
                ensure_ascii=False,
                indent=2,
            ),
            encoding="utf-8",
        )


if __name__ == "__main__":
    main()
