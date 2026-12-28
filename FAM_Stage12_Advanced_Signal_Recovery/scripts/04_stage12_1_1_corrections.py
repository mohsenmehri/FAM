#!/usr/bin/env python3
"""
Stage 12.1.1 — Corrected Data Contract & Full Linkage Audit.
Produces: FAM_Stage12_Advanced_Signal_Recovery/results/09_corrected_data_contract.csv
"""
import csv
import io
import zipfile
from collections import Counter
from pathlib import Path

RUNS = ["R0", "HB5", "SOFT", "B2", "C2", "B9", "D6", "D8"]
OUT_CSV = Path("FAM_Stage12_Advanced_Signal_Recovery/results/09_corrected_data_contract.csv")
OUT_CSV.parent.mkdir(parents=True, exist_ok=True)


def iter_csv(zf, name):
    with zf.open(name) as raw:
        ts = io.TextIOWrapper(raw, encoding="utf-8-sig", errors="replace", newline="")
        first = ts.readline()
        if not first.lower().startswith("sep="):
            ts = io.TextIOWrapper(zf.open(name), encoding="utf-8-sig", errors="replace", newline="")
        yield from csv.DictReader(ts)


def main():
    rows = []
    for run_id in RUNS:
        zpath = Path(f"/tmp/fam_s12_work/{run_id}_full.zip")
        with zipfile.ZipFile(zpath) as zf:
            names = zf.namelist()
            sg_name = next(n for n in names if "Phase5_SignalGate" in n)
            feat_name = next(n for n in names if "RX_XAUUSD_RX_1388707200_XAUUSD_Features.csv" in n)
            lbl_name = next(n for n in names if "RX_XAUUSD_RX_1388707200_XAUUSD_Labels.csv" in n)
            r33_name = next(n for n in names if "FAM_R33_" in n)
            r35c_name = next(n for n in names if "FAM_R35C_" in n)
            r35d_name = next(n for n in names if "FAM_R35D_" in n)
            r36_name = next(n for n in names if "FAM_R36B_FIX2_" in n)

            gate_counts = Counter()
            exec_counts = Counter()
            sg_setups = set()
            sg_signals = set()
            for r in iter_csv(zf, sg_name):
                gate_counts[(r.get("GateDecision") or "").strip()] += 1
                exec_counts[(r.get("ExecutionStatus") or "").strip()] += 1
                sg_signals.add((r.get("SignalID") or "").strip())
                sid = (r.get("SetupID") or "").strip()
                if sid and sid != "0":
                    sg_setups.add(sid)

            feat_setups = set((r.get("SetupID") or "").strip() for r in iter_csv(zf, feat_name) if (r.get("SetupID") or "").strip())
            lbl_setups = set()
            eot_open = 0
            completed = 0
            censored = 0
            for r in iter_csv(zf, lbl_name):
                sid = (r.get("SetupID") or "").strip()
                if sid:
                    lbl_setups.add(sid)
                ev = (r.get("FinalEvent") or "").strip()
                fin = (r.get("IsFinalized") or "").strip()
                cen = (r.get("IsCensored") or "").strip()
                if cen == "1" or ev == "EOT_OPEN":
                    eot_open += 1
                if cen == "1":
                    censored += 1
                if fin == "1" and ev not in ("EOT_OPEN", ""):
                    completed += 1

            r33_count = sum(1 for _ in iter_csv(zf, r33_name))
            r35c_setups = set((r.get("SetupID") or "").strip() for r in iter_csv(zf, r35c_name) if (r.get("SetupID") or "").strip())
            r35d_setups = set((r.get("SetupID") or "").strip() for r in iter_csv(zf, r35d_name) if (r.get("SetupID") or "").strip())
            r36_setups = set((r.get("SetupID") or "").strip() for r in iter_csv(zf, r36_name) if (r.get("SetupID") or "").strip())

            orphan_lbl_vs_sg = len(lbl_setups - sg_setups)
            orphan_sg_vs_lbl = len(sg_setups - lbl_setups)
            orphan_r36_vs_lbl = len(r36_setups - lbl_setups)

            row = {
                "run_id": run_id,
                "sg_total": len(sg_signals),
                "sg_setups_nonempty": len(sg_setups),
                "rx_features_setups": len(feat_setups),
                "rx_labels_setups": len(lbl_setups),
                "r33_rows": r33_count,
                "r35c_setups": len(r35c_setups),
                "r35d_setups": len(r35d_setups),
                "r36_setups": len(r36_setups),
                "completed_labels": completed,
                "eot_open_or_censored": eot_open,
                "censored_flag_1": censored,
                "orphan_lbl_not_in_sg": orphan_lbl_vs_sg,
                "orphan_sg_not_in_lbl": orphan_sg_vs_lbl,
                "orphan_r36_not_in_lbl": orphan_r36_vs_lbl,
                "gate_ALLOW": gate_counts.get("ALLOW", 0) + gate_counts.get("ACCEPT", 0) + gate_counts.get("PASS", 0),
                "gate_REJECT_FILTER": gate_counts.get("REJECT_FILTER", 0),
                "gate_REJECT_INVALID": gate_counts.get("REJECT_INVALID", 0),
                "gate_BYPASS": gate_counts.get("BYPASS", 0) + gate_counts.get("BYPASSED", 0),
                "exec_EXECUTED": exec_counts.get("EXECUTED", 0) + exec_counts.get("FILLED", 0) + exec_counts.get("OPENED", 0),
                "exec_FAILED": exec_counts.get("EXECUTION_FAILED", 0),
                "exec_SKIPPED_OR_OTHER": sum(
                    v for k, v in exec_counts.items()
                    if k not in ("EXECUTED", "FILLED", "OPENED", "EXECUTION_FAILED")
                ),
            }
            rows.append(row)
            print(
                f"{run_id:4s} | SG={row['sg_total']} Setups={row['sg_setups_nonempty']} "
                f"Feat={row['rx_features_setups']} Lbl={row['rx_labels_setups']} "
                f"R35D={row['r35d_setups']} R36={row['r36_setups']} "
                f"Orphans={orphan_lbl_vs_sg}/{orphan_sg_vs_lbl}/{orphan_r36_vs_lbl} "
                f"EOT={eot_open}"
            )

    with OUT_CSV.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        w.writeheader()
        w.writerows(rows)
    print(f"Wrote {len(rows)} rows to {OUT_CSV}")


if __name__ == "__main__":
    main()
