#!/usr/bin/env python3
"""Reproduce the FAM candidate-to-execution linkage and STOP-vs-TP AUC table.

Run from a local checkout with the pinned export files:
python scripts/reproduce_candidate_linkage.py \
  --features exports/backtest_new_20261223/csv/RX_XAUUSD_RX_1388707200_XAUUSD_Features.csv \
  --labels exports/backtest_new_20261223/csv/RX_XAUUSD_RX_1388707200_XAUUSD_Labels.csv \
  --candidate-dir exports/backtest_new_20261223/csv/DivergenceCandidates_parts

Research-only. No trading logic or thresholds are produced.
"""
import argparse
import csv
import json
import random
from pathlib import Path

METRICS = (
    "quality", "gap12", "gap23", "span", "spreadATR",
    "rsiSpread", "minProm", "symmetry",
)
SCALE_NAMES = ("SUPER_MINOR", "MINOR", "MID_MAJOR", "MAJOR")


def median(values):
    values = sorted(values)
    if not values:
        return None
    return values[(len(values) - 1) // 2]


def auc(stop_values, tp_values):
    tp = sorted(tp_values)
    wins = ties = 0
    import bisect
    for value in stop_values:
        left = bisect.bisect_left(tp, value)
        right = bisect.bisect_right(tp, value)
        wins += left
        ties += right - left
    return (wins + ties / 2) / (len(stop_values) * len(tp))


def bootstrap_ci(stop_values, tp_values, replicates=300, seed=20261224):
    rng = random.Random(seed)
    values = []
    for _ in range(replicates):
        s = [stop_values[rng.randrange(len(stop_values))] for _ in stop_values]
        t = [tp_values[rng.randrange(len(tp_values))] for _ in tp_values]
        values.append(auc(s, t))
    values.sort()
    return values[int(0.025 * (replicates - 1))], values[int(0.975 * (replicates - 1))]


def read_dicts(path, delimiter=","):
    with open(path, newline="", encoding="utf-8-sig") as handle:
        yield from csv.DictReader(handle, delimiter=delimiter)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--features", required=True)
    parser.add_argument("--labels", required=True)
    parser.add_argument("--candidate-dir", required=True)
    parser.add_argument("--output", default="FAM_Divergence_Candidate_AUC_reproduced.csv")
    parser.add_argument("--summary-output", default="FAM_Divergence_Candidate_Linkage_summary.json")
    parser.add_argument("--bootstrap", type=int, default=300)
    args = parser.parse_args()

    labels = {}
    for row in read_dicts(args.labels):
        labels[row["SetupID"]] = {
            "event": row["FinalEvent"],
            "step4": row["ReachedStep4"] == "1",
            "step5": row["ReachedStep5"] == "1",
        }

    signal_by_key = {}
    duplicate_feature_keys = 0
    for row in read_dicts(args.features):
        key = row["SignalTime"] + "|" + row["Direction"]
        if key in signal_by_key:
            duplicate_feature_keys += 1
            continue
        signal_by_key[key] = {"setup_id": row["SetupID"], **labels[row["SetupID"]]}

    groups = {}
    candidate_files = sorted(Path(args.candidate_dir).glob("*DivergenceCandidates_part*.csv"))
    if not candidate_files:
        raise SystemExit("No candidate part CSVs found.")
    candidate_rows = 0
    for path in candidate_files:
        print(f"Reading {path.name}", flush=True)
        for row in read_dicts(path, delimiter=";"):
            candidate_rows += 1
            key = row["ConfirmationTime"] + "|" + row["Side"]
            if key not in signal_by_key:
                continue
            group = groups.setdefault(key, {
                **signal_by_key[key], "n": 0, "clear": 0, "lag0": 0,
                "values": {name: [] for name in METRICS}, "scale_quality": {},
            })
            group["n"] += 1
            group["clear"] += row["LineClearPass"] == "1"
            group["lag0"] += row["RSILag3"] == "0"
            columns = {
                "quality": "QualityScore", "gap12": "Gap12", "gap23": "Gap23",
                "span": "Span", "spreadATR": "PriceSpreadATR14",
                "rsiSpread": "RSISpread", "minProm": "MinPromATR14",
                "symmetry": "GapSymmetry",
            }
            for name, column in columns.items():
                try:
                    value = float(row[column])
                except (TypeError, ValueError):
                    continue
                if value == value and abs(value) != float("inf"):
                    group["values"][name].append(value)
            try:
                quality = float(row["QualityScore"])
            except (TypeError, ValueError):
                quality = float("-inf")
            scale = row["PivotScale"]
            group["scale_quality"][scale] = max(group["scale_quality"].get(scale, float("-inf")), quality)

    records = []
    for key, group in groups.items():
        record = {
            **group,
            "clear_any": 1.0 if group["clear"] else 0.0,
            "clear_rate": group["clear"] / group["n"],
            "lag0_share": group["lag0"] / group["n"],
        }
        for name, values in group["values"].items():
            record[name] = median(values)
        for scale, value in group["scale_quality"].items():
            record["q_" + scale] = value
        records.append(record)

    stop = [r for r in records if r["event"] == "STOP"]
    tp = [r for r in records if r["event"] == "TP"]
    metric_specs = [
        ("QualityScore_median_per_setup", "quality"),
        ("MID_MAJOR_QualityScore", "q_MID_MAJOR"),
        ("MINOR_QualityScore", "q_MINOR"),
        ("SUPER_MINOR_QualityScore", "q_SUPER_MINOR"),
        ("MAJOR_QualityScore", "q_MAJOR"),
        ("LineClearAny", "clear_any"),
        ("LineClearRate", "clear_rate"),
        ("RSILag3ZeroShare", "lag0_share"),
        ("RSISpreadMedian", "rsiSpread"),
        ("MinPromATR14Median", "minProm"),
        ("Gap12Median", "gap12"),
        ("Gap23Median", "gap23"),
        ("SpanMedian", "span"),
        ("PriceSpreadATR14Median", "spreadATR"),
        ("GapSymmetryMedian", "symmetry"),
    ]

    output = []
    for name, field in metric_specs:
        s = [r[field] for r in stop if r.get(field) is not None]
        t = [r[field] for r in tp if r.get(field) is not None]
        if not s or not t:
            continue
        point = auc(s, t)
        low, high = bootstrap_ci(s, t, args.bootstrap)
        output.append({
            "feature": name, "orientation": "higher_more_STOP",
            "auc": f"{point:.3f}", "bootstrap_ci95_low": f"{low:.3f}",
            "bootstrap_ci95_high": f"{high:.3f}", "n_stop": len(s),
            "n_tp": len(t), "stop_median": median(s), "tp_median": median(t),
            "bootstrap_replicates": args.bootstrap,
            "multiplicity_adjusted": "no",
            "status": "exploratory_full_sample",
        })

    with open(args.output, "w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(output[0]))
        writer.writeheader()
        writer.writerows(output)

    summary = {
        "feature_signal_keys": len(signal_by_key),
        "duplicate_feature_keys": duplicate_feature_keys,
        "candidate_parts": len(candidate_files),
        "candidate_rows": candidate_rows,
        "matched_signal_keys": len(records),
        "unmatched_signal_keys": len(signal_by_key) - len(records),
        "matched_stop_setups": len(stop),
        "matched_tp_setups": len(tp),
        "matched_other_setups": len(records) - len(stop) - len(tp),
        "matched_candidate_rows": sum(r["n"] for r in records),
        "candidate_rows_per_signal_median": median([r["n"] for r in records]),
        "stop_with_any_line_clear": sum(r["clear_any"] > 0 for r in stop),
        "tp_with_any_line_clear": sum(r["clear_any"] > 0 for r in tp),
        "status": "exploratory_not_production_validation",
    }
    Path(args.summary_output).write_text(json.dumps(summary, indent=2), encoding="utf-8")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
