#!/usr/bin/env python3
"""
Stage 12.3.1 & Stage 12.4 — Ladder Risk, 6-TF Feature Inventory & $300 Stop Censoring.
Generates results/27_*.csv through results/36_*.csv using only Python stdlib.
"""
import bisect
import csv
import io
import math
import statistics
import zipfile
from collections import Counter, defaultdict
from datetime import datetime
from pathlib import Path

RUNS = ["R0", "HB5", "SOFT", "B2", "C2", "B9", "D6", "D8"]
OUT_DIR = Path("FAM_Stage12_Advanced_Signal_Recovery/results")
OUT_DIR.mkdir(parents=True, exist_ok=True)


def parse_float(v):
    if v is None or v == "":
        return None
    try:
        x = float(v)
        return None if (math.isnan(x) or math.isinf(x)) else x
    except ValueError:
        return None


def parse_dt(s):
    for fmt in ("%Y.%m.%d %H:%M:%S", "%Y.%m.%d %H:%M"):
        try:
            return datetime.strptime((s or "").strip(), fmt)
        except ValueError:
            continue
    return None


def percentile(vals, p):
    if not vals:
        return None
    s = sorted(vals)
    k = (len(s) - 1) * (p / 100.0)
    f = math.floor(k)
    c = math.ceil(k)
    if f == c:
        return s[int(k)]
    return s[f] * (c - k) + s[c] * (k - f)


def roc_auc(pos_vals, neg_vals):
    if not pos_vals or not neg_vals:
        return None
    neg_sorted = sorted(neg_vals)
    wins = 0.0
    ties = 0.0
    for p in pos_vals:
        lo = bisect.bisect_left(neg_sorted, p)
        hi = bisect.bisect_right(neg_sorted, p)
        wins += lo
        ties += (hi - lo)
    return (wins + 0.5 * ties) / (len(pos_vals) * len(neg_vals))


def fmt(v, nd=4):
    if v is None:
        return ""
    if isinstance(v, float):
        return f"{v:.{nd}f}"
    return str(v)


def write_csv(path, rows):
    if not rows:
        return
    with path.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        w.writeheader()
        w.writerows(rows)


def main():
    # 1) 27_complete_6tf_feature_inventory.csv (from R0 RX_Features + R34B)
    inv_rows = []
    tfs = ["M1", "M5", "M15", "M30", "H1", "H4"]
    with zipfile.ZipFile("/tmp/fam_s12_work/R0_full.zip") as zf:
        names = zf.namelist()
        feat_name = next(n for n in names if "RX_XAUUSD_RX_1388707200_XAUUSD_Features.csv" in n)
        r34_name = next(n for n in names if "FAM_R34B_" in n)
        with zf.open(feat_name) as raw:
            ts = io.TextIOWrapper(raw, encoding="utf-8-sig", errors="replace", newline="")
            reader = csv.DictReader(ts)
            fcols = reader.fieldnames or []
            for col in fcols:
                tf = next((t for t in tfs if f"_{t}" in col or col.startswith(f"{t}_")), "CROSS_OR_META")
                inv_rows.append({"source": "RX_Features", "column": col, "timeframe": tf, "timing": "ENTRY_SNAPSHOT"})
        with zf.open(r34_name) as raw:
            ts = io.TextIOWrapper(raw, encoding="utf-8-sig", errors="replace", newline="")
            reader = csv.DictReader(ts)
            for col in (reader.fieldnames or []):
                inv_rows.append({"source": "FAM_R34B", "column": col, "timeframe": "MULTI_TF_ROW", "timing": "PER_STEP_EVOLUTION"})
    write_csv(OUT_DIR / "27_complete_6tf_feature_inventory.csv", inv_rows)
    print(f"27: Inventoried {len(inv_rows)} columns (RX_Features + R34B)")

    # 2) Across all 8 runs: 28_ladder_transitions, 29_durations, 32_stop300_censoring, 33_competing_risks, 34_mae_mfe, 35_r36
    trans_rows = []
    dur_rows = []
    cens_rows = []
    comp_rows = []
    tail_rows = []
    r36_rows = []

    dur_by_trans = defaultdict(list)  # from R0 completed
    d_by_year = defaultdict(list)
    spread_d_by_year = defaultdict(list)
    evo = defaultdict(lambda: {"rsi": [], "adx": [], "atr": []})

    for run_id in RUNS:
        with zipfile.ZipFile(f"/tmp/fam_s12_work/{run_id}_full.zip") as zf:
            names = zf.namelist()
            lbl_name = next(n for n in names if "RX_XAUUSD_RX_1388707200_XAUUSD_Labels.csv" in n)
            r35d_name = next(n for n in names if "FAM_R35D_" in n)
            r36_name = next(n for n in names if "FAM_R36B_FIX2_" in n)

            with zf.open(lbl_name) as raw:
                ts = io.TextIOWrapper(raw, encoding="utf-8-sig", errors="replace", newline="")
                labels = list(csv.DictReader(ts))
            with zf.open(r35d_name) as raw:
                ts = io.TextIOWrapper(raw, encoding="utf-8-sig", errors="replace", newline="")
                r35d = {r["SetupID"]: r for r in csv.DictReader(ts) if r.get("SetupID")}
            with zf.open(r36_name) as raw:
                ts = io.TextIOWrapper(raw, encoding="utf-8-sig", errors="replace", newline="")
                r36 = list(csv.DictReader(ts))

            comp = [r for r in labels if r.get("IsFinalized") == "1" and (r.get("FinalEvent") or "").strip() not in ("EOT_OPEN", "")]
            n = len(comp)
            s_cnt = {k: sum(1 for r in comp if int(float(r.get("MaxStep") or 0)) >= k) for k in (1, 2, 3, 4, 5)}
            trans_rows.append({
                "run_id": run_id,
                "completed": n,
                "Step1": s_cnt[1],
                "Step2": s_cnt[2],
                "Step3": s_cnt[3],
                "Step4": s_cnt[4],
                "Step5": s_cnt[5],
                "P_S2_given_S1_pct": round(100.0 * s_cnt[2] / s_cnt[1], 2) if s_cnt[1] else 0.0,
                "P_S3_given_S2_pct": round(100.0 * s_cnt[3] / s_cnt[2], 2) if s_cnt[2] else 0.0,
                "P_S4_given_S3_pct": round(100.0 * s_cnt[4] / s_cnt[3], 2) if s_cnt[3] else 0.0,
                "P_S5_given_S4_pct": round(100.0 * s_cnt[5] / s_cnt[4], 2) if s_cnt[4] else 0.0,
                "Step4p_pct": round(100.0 * s_cnt[4] / n, 2) if n else 0.0,
                "Step5_pct": round(100.0 * s_cnt[5] / n, 2) if n else 0.0,
            })

            stops = [r for r in comp if "STOP" in (r.get("FinalEvent") or "")]
            stop_by_step = Counter(int(float(r.get("MaxStep") or 0)) for r in stops)
            cens_rows.append({
                "run_id": run_id,
                "total_stops": len(stops),
                "stop_at_S1": stop_by_step.get(1, 0),
                "stop_at_S2": stop_by_step.get(2, 0),
                "stop_at_S3": stop_by_step.get(3, 0),
                "stop_at_S4": stop_by_step.get(4, 0),
                "stop_at_S5": stop_by_step.get(5, 0),
                "pct_stopped_before_S5": round(100.0 * sum(v for k, v in stop_by_step.items() if k < 5) / len(stops), 2) if stops else 0.0,
            })

            # Competing risks summary
            tp_cnt = sum(1 for r in comp if "STOP" not in (r.get("FinalEvent") or ""))
            eot_cnt = len(labels) - n
            comp_rows.append({
                "run_id": run_id,
                "total_setups": len(labels),
                "tp_closed": tp_cnt,
                "stop_300": len(stops),
                "eot_censored": eot_cnt,
                "tp_rate_pct": round(100.0 * tp_cnt / len(labels), 2) if labels else 0.0,
                "stop_rate_pct": round(100.0 * len(stops) / len(labels), 3) if labels else 0.0,
            })

            # MAE/MFE money percentiles
            maes = [parse_float(r.get("MAEMoney")) for r in comp]
            maes = [x for x in maes if x is not None]
            mfes = [parse_float(r.get("MFEMoney")) for r in comp]
            mfes = [x for x in mfes if x is not None]
            tail_rows.append({
                "run_id": run_id,
                "n": len(maes),
                "MAE_p50": fmt(percentile(maes, 50), 2),
                "MAE_p90": fmt(percentile(maes, 90), 2),
                "MAE_p95": fmt(percentile(maes, 95), 2),
                "MAE_p99": fmt(percentile(maes, 99), 2),
                "MFE_p50": fmt(percentile(mfes, 50), 2),
                "MFE_p90": fmt(percentile(mfes, 90), 2),
                "MFE_p95": fmt(percentile(mfes, 95), 2),
            })

            # R36 summary
            mgs = [parse_float(r.get("MinGross")) for r in r36 if parse_float(r.get("MinGross")) is not None]
            st_cnt = Counter((r.get("Status") or "").strip() for r in r36)
            t_to_min_hrs = []
            for r in r36:
                sm = parse_float(r.get("StartMsc"))
                mm = parse_float(r.get("MinGrossMsc"))
                if sm is not None and mm is not None and mm >= sm:
                    t_to_min_hrs.append((mm - sm) / 3600000.0)
            r36_rows.append({
                "run_id": run_id,
                "r36_count": len(r36),
                "ge_900": sum(1 for x in mgs if x <= -900),
                "ge_3000": sum(1 for x in mgs if x <= -3000),
                "ge_10000": sum(1 for x in mgs if x <= -10000),
                "MODEL_TARGET_HIT": st_cnt.get("MODEL_TARGET_HIT", 0),
                "EOT_CENSORED": st_cnt.get("EOT_CENSORED", 0),
                "worst_min_gross": fmt(min(mgs) if mgs else None, 2),
                "median_hours_to_min_gross": fmt(statistics.median(t_to_min_hrs) if t_to_min_hrs else None, 2),
            })

            # R0 detailed durations, D geometry, and R34B step evolution
            if run_id == "R0":
                for r in comp:
                    t1 = parse_dt(r.get("Step1FillTime"))
                    t2 = parse_dt(r.get("Step2Time"))
                    t3 = parse_dt(r.get("Step3Time"))
                    t4 = parse_dt(r.get("Step4Time"))
                    t5 = parse_dt(r.get("Step5Time"))
                    for lbl_t, a, b in [("S1->S2", t1, t2), ("S2->S3", t2, t3), ("S3->S4", t3, t4), ("S4->S5", t4, t5)]:
                        if a and b and b >= a:
                            dur_by_trans[lbl_t].append((b - a).total_seconds() / 60.0)

                feat_name = next(n for n in names if "RX_XAUUSD_RX_1388707200_XAUUSD_Features.csv" in n)
                with zf.open(feat_name) as raw:
                    ts = io.TextIOWrapper(raw, encoding="utf-8-sig", errors="replace", newline="")
                    for r in csv.DictReader(ts):
                        dt = parse_dt(r.get("SignalTime"))
                        d = parse_float(r.get("ATRDistance"))
                        sd = parse_float(r.get("SpreadToLadderD"))
                        if dt and d is not None:
                            d_by_year[dt.year].append(d)
                            if sd is not None:
                                spread_d_by_year[dt.year].append(sd)

                r34_name = next(n for n in names if "FAM_R34B_" in n)
                with zf.open(r34_name) as raw:
                    ts = io.TextIOWrapper(raw, encoding="utf-8-sig", errors="replace", newline="")
                    for r in csv.DictReader(ts):
                        stp = (r.get("Step") or "").strip()
                        tf = (r.get("TF") or "").strip()
                        if stp in ("1", "2", "3", "4", "5") and tf:
                            key = (int(stp), tf)
                            for k, col in [("rsi", "RSI"), ("adx", "ADX"), ("atr", "ATR")]:
                                v = parse_float(r.get(col))
                                if v is not None:
                                    evo[key][k].append(v)

    for lbl_t in ("S1->S2", "S2->S3", "S3->S4", "S4->S5"):
        vals = dur_by_trans[lbl_t]
        dur_rows.append({
            "transition": lbl_t,
            "n": len(vals),
            "median_min": fmt(statistics.median(vals) if vals else None, 2),
            "mean_min": fmt(statistics.mean(vals) if vals else None, 2),
            "p90_min": fmt(percentile(vals, 90), 2),
        })

    evo_rows = []
    for (stp, tf), d in sorted(evo.items()):
        evo_rows.append({
            "Step": stp,
            "TF": tf,
            "n": len(d["rsi"]),
            "mean_RSI": fmt(statistics.mean(d["rsi"]) if d["rsi"] else None, 2),
            "mean_ADX": fmt(statistics.mean(d["adx"]) if d["adx"] else None, 2),
            "mean_ATR": fmt(statistics.mean(d["atr"]) if d["atr"] else None, 4),
        })

    d_rows = []
    for yr in sorted(d_by_year):
        dv = d_by_year[yr]
        sv = spread_d_by_year[yr]
        d_rows.append({
            "year": yr,
            "n_setups": len(dv),
            "median_D": fmt(statistics.median(dv), 4),
            "mean_D": fmt(statistics.mean(dv), 4),
            "median_SpreadToD": fmt(statistics.median(sv) if sv else None, 4),
        })

    # 36_multiobjective_risk_feature_ranking.csv (comparing STOP vs Step4+ vs Step5|Step4 AUC from 21_six_timeframe_indicator_matrix.csv)
    rank_rows = []
    mat_path = OUT_DIR / "21_six_timeframe_indicator_matrix.csv"
    with mat_path.open(encoding="utf-8") as f:
        mat = list(csv.DictReader(f))
    feat_list = [
        "ATR_M1", "S4_PreEntry_D_bps", "DI_AgainstCount", "S7_EMAs_Ag24",
        "S4_M30_ADXSlope5", "S4_M15_ADX_AgainstOnly", "S11_M5_AgEMA200_ATR",
        "S7_HTF_PriceAgEMA200", "S7_Gann_HTF4_Aligned", "GannAligned", "RSI_M5_Slope5",
    ]
    for col in feat_list:
        stop_p = [parse_float(r[col]) for r in mat if r["IsStop"] == "1" and parse_float(r[col]) is not None]
        stop_n = [parse_float(r[col]) for r in mat if r["IsStop"] == "0" and parse_float(r[col]) is not None]
        s4_p = [parse_float(r[col]) for r in mat if int(r["MaxStep"]) >= 4 and parse_float(r[col]) is not None]
        s4_n = [parse_float(r[col]) for r in mat if int(r["MaxStep"]) <= 3 and parse_float(r[col]) is not None]
        s5_p = [parse_float(r[col]) for r in mat if int(r["MaxStep"]) >= 5 and parse_float(r[col]) is not None]
        s5_n = [parse_float(r[col]) for r in mat if int(r["MaxStep"]) == 4 and parse_float(r[col]) is not None]
        a_stop = roc_auc(stop_p, stop_n)
        a_s4 = roc_auc(s4_p, s4_n)
        a_s5 = roc_auc(s5_p, s5_n)
        rank_rows.append({
            "feature": col,
            "auc_STOP": fmt(a_stop, 4),
            "auc_Step4p": fmt(a_s4, 4),
            "auc_Step5_given_Step4": fmt(a_s5, 4),
            "same_sign_all_3": 1 if (a_stop and a_s4 and a_s5 and ((a_stop >= 0.5 and a_s4 >= 0.5 and a_s5 >= 0.5) or (a_stop < 0.5 and a_s4 < 0.5 and a_s5 < 0.5))) else 0,
        })

    write_csv(OUT_DIR / "28_ladder_transitions.csv", trans_rows)
    write_csv(OUT_DIR / "29_step_to_step_durations.csv", dur_rows)
    write_csv(OUT_DIR / "30_indicator_evolution_by_step.csv", evo_rows)
    write_csv(OUT_DIR / "31_d_atr_spread_geometry.csv", d_rows)
    write_csv(OUT_DIR / "32_stop300_censoring_analysis.csv", cens_rows)
    write_csv(OUT_DIR / "33_competing_risks_analysis.csv", comp_rows)
    write_csv(OUT_DIR / "34_mae_mfe_tail_risk.csv", tail_rows)
    write_csv(OUT_DIR / "35_r36_path_and_recovery_analysis.csv", r36_rows)
    write_csv(OUT_DIR / "36_multiobjective_risk_feature_ranking.csv", rank_rows)
    print("DONE! Wrote Stage 12.4 CSVs (27..36).")


if __name__ == "__main__":
    main()
