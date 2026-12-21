"""One-command reproducible builder for FAM_Audit_V2.xlsx.

Usage:
    python build_v2.py --extracted-dir /path/to/out --output FAM_Audit_V2.xlsx
"""
from __future__ import annotations

import argparse
import json
import shutil
import tempfile
import time
from collections import defaultdict
from pathlib import Path

from v2_build_workbook import build_workbook_v2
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
    analyze_real_costs,
)
from v2_stream_datasets import run_all_streaming
from v2_verify_workbook import verify_workbook


def main() -> None:
    ap = argparse.ArgumentParser(description="Reproduce FAM 2.3.3 Audit Workbook V2 from extracted MT5 archive.")
    ap.add_argument("--extracted-dir", type=Path, required=True, help="Directory containing extracted Files/20261221.log and Files/FAM_Runs/...")
    ap.add_argument("--output", type=Path, default=Path("FAM_Audit_V2.xlsx"), help="Output Excel workbook path")
    ap.add_argument("--summary-json", type=Path, default=None, help="Optional path to dump computed verification & analytics JSON summary")
    args = ap.parse_args()

    t0 = time.monotonic()
    root, run_dir, log_path, manifest = resolve_archive_paths(args.extracted_dir)
    print(f"[1/7] Resolved run: {manifest['run_id']} | log={log_path.name}")

    # Load core mid-sized tables once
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

    ds07_by_sid: dict[str, list[dict[str, str]]] = defaultdict(list)
    for r in iter_csv_dicts(find_dataset_file(run_dir, "StepPlacementResearch_*.csv"), ","):
        ds07_by_sid[r["SetupID"]].append(r)

    print(f"[2/7] Core CSVs loaded: labels={len(labels):,}, signals={len(signals_all):,}, features={len(features_by_sid):,}")

    # Single-pass MT5 journal scan (733 MB UTF-16LE read ONCE!)
    t_j = time.monotonic()
    journal = parse_journal_single_pass(log_path)
    print(
        f"[3/7] Journal single-pass done in {time.monotonic() - t_j:.1f}s: "
        f"shots={len(journal['screenshots'])}, margin_err={len(journal['margin_rejections'])}, "
        f"stop_out={len(journal['stop_out_events'])}, s5715_lines={len(journal['setup_5715_timeline'])}"
    )

    # Single-pass streaming of DS-02 (1.09M), DS-04 (1.09M / 4.27 GB), and remaining datasets
    t_s = time.monotonic()
    stream_data = run_all_streaming(run_dir, manifest)
    print(
        f"[4/7] Streaming datasets done in {time.monotonic() - t_s:.1f}s: "
        f"DS-02={stream_data['ds02']['total_rows']:,} ({stream_data['ds02']['elapsed_sec']}s), "
        f"DS-04={stream_data['ds04']['total_rows']:,} ({stream_data['ds04']['elapsed_sec']}s)"
    )

    # Real Costs, Account Risk, and Entry-Time Indicators
    costs_data = analyze_real_costs(labels, sigs_exec, ds07_by_sid, journal)
    risk_data = analyze_account_risk(labels, features_by_sid, sigs_exec, journal)
    ind_data = analyze_entry_indicators(labels, features_by_sid, sigs_exec, gann_by_sid)
    print(
        f"[5/7] Analytics ready: losing_non_stop={len(costs_data['losing_non_stop'])}, "
        f"balance_curve={len(risk_data['curve']):,}, indicator_groups={len(ind_data['group_rows']):,}, "
        f"indicator_quantiles={len(ind_data['quantile_rows']):,}"
    )

    # Audit 178 screenshots using temporary thumbnail workspace, build Excel, then clean up temp dir
    tmp_dir = Path(tempfile.mkdtemp(prefix="fam_audit_v2_thumbs_"))
    try:
        photos = audit_screenshots(root, tmp_dir, labels_by_sid, features_by_sid, sigs_exec, gann_by_sid, journal)
        print(f"[6/7] Audited {len(photos)} PNG screenshots; building {args.output} ...")
        build_workbook_v2(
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

    # Independent automated verification of the generated workbook!
    ver = verify_workbook(args.output, args.extracted_dir)
    print(
        f"[7/7] Verification: {ver['status']} | sheets={ver['sheet_count']} | "
        f"formulas={ver['total_formulas']:,} | twoCell_imgs={ver['two_cell_images_verified']} | "
        f"charts={ver['chart_count']} | size={ver['file_size_bytes']:,} B | "
        f"SHA256={ver['sha256']} | total_elapsed={time.monotonic() - t0:.1f}s"
    )
    if ver["errors"]:
        print("VERIFICATION ERRORS:", ver["errors"])
        raise SystemExit(1)

    if args.summary_json is not None:
        summary_payload = {
            "verification": ver,
            "ds02_summary": {
                "total_rows": stream_data["ds02"]["total_rows"],
                "by_scale": stream_data["ds02"]["by_scale"],
                "by_pattern": stream_data["ds02"]["by_pattern"],
                "by_side": stream_data["ds02"]["by_side"],
            },
            "ds04_summary": {
                "total_rows": stream_data["ds04"]["total_rows"],
                "target_hit_12bar": stream_data["ds04"]["target_hit_12bar"],
                "target_hit_12bar_rate": stream_data["ds04"]["target_hit_12bar_rate"],
                "censor_reasons": stream_data["ds04"]["censor_reasons"],
                "by_record_source": stream_data["ds04"]["by_record_source"],
                "horizons": stream_data["ds04"]["horizons"],
            },
            "costs_summary": costs_data["summary_table"],
            "risk_summary": risk_data["summary"],
            "margin_summary": risk_data["margin_summary"],
            "setup_5742_legs": risk_data["setup_5742_legs"],
            "setup_5715_timeline": journal["setup_5715_timeline"],
        }
        args.summary_json.write_text(json.dumps(summary_payload, ensure_ascii=False, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
