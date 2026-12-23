#!/usr/bin/env python3
"""Reproduce the exploratory FAM walk-forward retention table.

Inputs are the source-commit RX_Features.csv and RX_Labels.csv.
Uses only Python stdlib. This is a research script, not a trading signal.
"""
import csv
import bisect
import argparse
from pathlib import Path

FEATURES = {
    "M1_EMA200_Aligned": lambda r: (1 if r["Direction"] == "BUY" else -1) * float(r["M1_EMA200DistATR"]),
    "M15_DI_Aligned": lambda r: (float(r["M15_DIPlus"]) - float(r["M15_DIMinus"])) if r["Direction"] == "BUY" else (float(r["M15_DIMinus"]) - float(r["M15_DIPlus"])),
    "M30_CCI_Aligned": lambda r: (1 if r["Direction"] == "BUY" else -1) * float(r["M30_CCI"]),
}
COMBOS = [
    ("M1_EMA200_Aligned",),
    ("M1_EMA200_Aligned", "M15_DI_Aligned"),
    ("M1_EMA200_Aligned", "M30_CCI_Aligned"),
    ("M1_EMA200_Aligned", "M15_DI_Aligned", "M30_CCI_Aligned"),
]
RETENTIONS = (0.70, 0.50, 0.30)


def read_csv(path):
    with open(path, newline="", encoding="utf-8-sig") as f:
        # RX files have a normal header (no sep= line).
        return list(csv.DictReader(f))


def percentile_rank(sorted_values, value):
    return bisect.bisect_left(sorted_values, value) / len(sorted_values)


def quantile(sorted_values, p):
    return sorted_values[min(len(sorted_values)-1, int((len(sorted_values)-1) * p))]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--features", required=True)
    ap.add_argument("--labels", required=True)
    ap.add_argument("--output", default="FAM_Filter_Validation_reproduced.csv")
    args = ap.parse_args()

    labels = {r["SetupID"]: r for r in read_csv(args.labels)}
    rows = []
    for r in read_csv(args.features):
        y = labels.get(r["SetupID"])
        if not y or y["FinalEvent"] == "EOT_OPEN":
            continue
        year = int(r["SignalTime"][:4])
        values = {k: fn(r) for k, fn in FEATURES.items()}
        if not all(v == v and abs(v) != float("inf") for v in values.values()):
            continue
        rows.append({
            "year": year,
            "step4": y["ReachedStep4"] == "1",
            "step5": y["ReachedStep5"] == "1",
            "stop": y["FinalEvent"] == "STOP",
            "values": values,
        })

    train = [r for r in rows if 2014 <= r["year"] <= 2022]
    test = [r for r in rows if 2023 <= r["year"] <= 2025]
    recent = [r for r in rows if r["year"] == 2026]
    if not train or not test:
        raise SystemExit("Training/test split is empty; check source files.")

    out = []
    for combo in COMBOS:
        sorted_train = {
            k: sorted(r["values"][k] for r in train)
            for k in combo
        }
        def score(row):
            return sum(percentile_rank(sorted_train[k], row["values"][k]) for k in combo) / len(combo)

        train_scores = sorted(score(r) for r in train)
        test_scores = [(r, score(r)) for r in test]
        recent_scores = [(r, score(r)) for r in recent]
        for retention in RETENTIONS:
            threshold = quantile(train_scores, 1-retention)
            kept = [r for r, s in test_scores if s >= threshold]
            recent_kept = [r for r, s in recent_scores if s >= threshold]
            n = len(kept)
            if not n:
                continue
            out.append({
                "filter": "+".join(combo),
                "retention_target_pct": round(retention*100),
                "train_threshold": f"{threshold:.6f}",
                "train_period": "2014-2022",
                "holdout_period": "2023-2025",
                "holdout_n": len(test),
                "retained_n": n,
                "retention_pct": f"{100*n/len(test):.2f}",
                "step4plus_n": sum(r["step4"] for r in kept),
                "step4plus_rate_pct": f"{100*sum(r['step4'] for r in kept)/n:.3f}",
                "step5_n": sum(r["step5"] for r in kept),
                "step5_rate_pct": f"{100*sum(r['step5'] for r in kept)/n:.3f}",
                "stop_n": sum(r["stop"] for r in kept),
                "stop_rate_pct": f"{100*sum(r['stop'] for r in kept)/n:.3f}",
                "base_step4plus_rate_pct": f"{100*sum(r['step4'] for r in test)/len(test):.3f}",
                "base_step5_rate_pct": f"{100*sum(r['step5'] for r in test)/len(test):.3f}",
                "base_stop_rate_pct": f"{100*sum(r['stop'] for r in test)/len(test):.3f}",
                "recent_2026_n": len(recent),
                "recent_2026_retained_n": len(recent_kept),
                "recent_2026_step4plus_n": sum(r["step4"] for r in recent_kept),
                "status": "exploratory_only_not_production_validated",
            })

    with open(args.output, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=list(out[0]))
        writer.writeheader()
        writer.writerows(out)
    print(f"rows={len(rows)} train={len(train)} holdout={len(test)} recent2026={len(recent)} output={args.output}")


if __name__ == "__main__":
    main()
