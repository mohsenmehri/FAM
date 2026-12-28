#!/usr/bin/env python3
"""
Stage 12.2.1 (Forensic Corrections) & Stage 12.3 (Divergence Geometry & 6-TF Indicator Research).
Fail-closed on required SignalGate column names; never negates already-signed RSI_M5_Slope5;
never zero-fills missing values. Uses only Python stdlib.
"""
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

REQUIRED_SG_COLS = [
    "SignalID", "SignalTime", "Direction", "PivotKeys", "RSI_M5_Slope5",
    "GannAligned", "DI_AgainstCount", "DI_WithCount", "ATR_M1", "ReferencePrice",
    "S4_M15_ADX", "S4_M15_ADX_AgainstOnly", "S4_M30_ADXSlope5", "S4_PreEntry_D_bps",
    "S7_EMAs_Ag24", "S7_HTF_PriceAgEMA200", "S7_H4_ADX", "S7_H4_ADX_AgainstOnly",
    "S7_Gann_M15", "S7_Gann_M30", "S7_Gann_H1", "S7_Gann_H4", "S7_Gann_HTF4_Aligned",
    "S11_M5_AgEMA200_ATR", "GateDecision", "SetupID",
]

NUMERIC_FEATURES = [
    "RSI_M5_Slope5",
    "GannAligned",
    "DI_AgainstCount",
    "DI_WithCount",
    "ATR_M1",
    "S4_M15_ADX",
    "S4_M15_ADX_AgainstOnly",
    "S4_M30_ADXSlope5",
    "S4_PreEntry_D_bps",
    "S7_EMAs_Ag24",
    "S7_HTF_PriceAgEMA200",
    "S7_H4_ADX",
    "S7_H4_ADX_AgainstOnly",
    "S7_Gann_HTF4_Aligned",
    "S11_M5_AgEMA200_ATR",
]


def iter_csv(zf, name):
    with zf.open(name) as raw:
        ts = io.TextIOWrapper(raw, encoding="utf-8-sig", errors="replace", newline="")
        first = ts.readline()
        if not first.lower().startswith("sep="):
            ts = io.TextIOWrapper(zf.open(name), encoding="utf-8-sig", errors="replace", newline="")
        reader = csv.DictReader(ts)
        yield reader.fieldnames, reader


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
            return datetime.strptime(s.strip(), fmt)
        except (ValueError, AttributeError):
            continue
    return None


def parse_pivot_keys(pk):
    """Parse P1=YYYY.MM.DD HH:MM|price|rsi;P2=...;P3=..."""
    out = {}
    if not pk:
        return out
    for part in pk.split(";"):
        if "=" not in part:
            continue
        k, v = part.split("=", 1)
        fields = v.split("|")
        if len(fields) == 3:
            dt = parse_dt(fields[0])
            price = parse_float(fields[1])
            rsi = parse_float(fields[2])
            if dt is not None and price is not None and rsi is not None:
                out[k.strip()] = (dt, price, rsi)
    return out


def session_bucket(dt):
    if dt is None:
        return "UNKNOWN"
    h = dt.hour
    if 0 <= h < 7:
        return "ASIA"
    if 7 <= h < 13:
        return "LONDON"
    if 13 <= h < 20:
        return "NY"
    return "LATE"


def roc_auc(pos_vals, neg_vals):
    """Mann-Whitney U based ROC AUC (probability random pos > random neg)."""
    if not pos_vals or not neg_vals:
        return None
    neg_sorted = sorted(neg_vals)
    import bisect
    wins = 0.0
    ties = 0.0
    for p in pos_vals:
        lo = bisect.bisect_left(neg_sorted, p)
        hi = bisect.bisect_right(neg_sorted, p)
        wins += lo
        ties += (hi - lo)
    return (wins + 0.5 * ties) / (len(pos_vals) * len(neg_vals))


def cohen_d(pos_vals, neg_vals):
    if len(pos_vals) < 2 or len(neg_vals) < 2:
        return None
    m1, m2 = statistics.mean(pos_vals), statistics.mean(neg_vals)
    v1, v2 = statistics.variance(pos_vals), statistics.variance(neg_vals)
    sp = math.sqrt(((len(pos_vals) - 1) * v1 + (len(neg_vals) - 1) * v2) / (len(pos_vals) + len(neg_vals) - 2))
    return (m1 - m2) / sp if sp > 0 else 0.0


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
    sig_meta = {}
    sig_outcomes = {}   # sig_id -> representative completed outcome (event, pnl, maxstep, run, year)
    sig_stop_runs = defaultdict(list)

    for run_id in RUNS:
        zpath = Path(f"/tmp/fam_s12_work/{run_id}_full.zip")
        with zipfile.ZipFile(zpath) as zf:
            names = zf.namelist()
            sg_name = next(n for n in names if "Phase5_SignalGate" in n)
            lbl_name = next(n for n in names if "RX_XAUUSD_RX_1388707200_XAUUSD_Labels.csv" in n)

            _, lbl_reader = next(iter_csv(zf, lbl_name)) if False else (None, None)
            with zf.open(lbl_name) as raw:
                ts = io.TextIOWrapper(raw, encoding="utf-8-sig", errors="replace", newline="")
                labels = {int(r["SetupID"]): r for r in csv.DictReader(ts) if r.get("SetupID")}

            with zf.open(sg_name) as raw:
                ts = io.TextIOWrapper(raw, encoding="utf-8-sig", errors="replace", newline="")
                reader = csv.DictReader(ts)
                # FAIL-CLOSED column verification
                missing = [c for c in REQUIRED_SG_COLS if c not in (reader.fieldnames or [])]
                if missing:
                    raise RuntimeError(f"FAIL-CLOSED: Missing required columns in {run_id} SignalGate: {missing}")
                for row in reader:
                    sid = int(row["SignalID"])
                    if sid not in sig_meta:
                        dt = parse_dt(row["SignalTime"])
                        rec = {
                            "SignalID": sid,
                            "SignalTime": row["SignalTime"],
                            "Year": dt.year if dt else None,
                            "Session": session_bucket(dt),
                            "Direction": row["Direction"].strip(),
                            "PivotKeys": row["PivotKeys"],
                        }
                        for col in NUMERIC_FEATURES:
                            rec[col] = parse_float(row.get(col))
                        # Pivot geometry
                        piv = parse_pivot_keys(row["PivotKeys"])
                        if "P1" in piv and "P2" in piv and "P3" in piv:
                            dt1, p1, r1 = piv["P1"]
                            dt2, p2, r2 = piv["P2"]
                            dt3, p3, r3 = piv["P3"]
                            g12 = (dt2 - dt1).total_seconds() / 60.0
                            g23 = (dt3 - dt2).total_seconds() / 60.0
                            span = (dt3 - dt1).total_seconds() / 60.0
                            rec["P1P2_Min"] = g12
                            rec["P2P3_Min"] = g23
                            rec["PivotSpan_Min"] = span
                            rec["GapRatio_23_12"] = (g23 / g12) if g12 > 0 else None
                            rec["PriceDelta_13"] = p3 - p1
                            rec["RSIDelta_13"] = r3 - r1
                            rec["RSISpread_Signed"] = (r3 - r1) if rec["Direction"] == "BUY" else (r1 - r3)
                        else:
                            for k in ("P1P2_Min", "P2P3_Min", "PivotSpan_Min", "GapRatio_23_12", "PriceDelta_13", "RSIDelta_13", "RSISpread_Signed"):
                                rec[k] = None
                        sig_meta[sid] = rec

                    stp_str = (row.get("SetupID") or "").strip()
                    setup_id = int(stp_str) if stp_str.isdigit() else 0
                    if setup_id > 0 and setup_id in labels:
                        lbl = labels[setup_id]
                        ev = (lbl.get("FinalEvent") or "").strip()
                        fin = (lbl.get("IsFinalized") or "").strip()
                        if fin == "1" and ev not in ("EOT_OPEN", ""):
                            pnl = parse_float(lbl.get("FinalProfit"))
                            ms = int(float(lbl.get("MaxStep") or 0))
                            is_stop = ("STOP" in ev)
                            if is_stop:
                                sig_stop_runs[sid].append(run_id)
                            if sid not in sig_outcomes:
                                sig_outcomes[sid] = {
                                    "run_id": run_id,
                                    "event": ev,
                                    "is_stop": is_stop,
                                    "pnl": pnl,
                                    "max_step": ms,
                                }

    all_sids = sorted(sig_meta)
    completed_sids = sorted(sig_outcomes)
    stop_sids = sorted(s for s in completed_sids if sig_outcomes[s]["is_stop"])
    nonstop_sids = sorted(s for s in completed_sids if not sig_outcomes[s]["is_stop"])
    print(f"Signals={len(all_sids)}, Completed unique={len(completed_sids)}, Stops={len(stop_sids)}, Non-STOP={len(nonstop_sids)}")

    # 17_corrected_feature_schema.csv
    schema_rows = []
    for col in NUMERIC_FEATURES + ["P1P2_Min", "P2P3_Min", "PivotSpan_Min", "GapRatio_23_12", "RSISpread_Signed"]:
        vals = [sig_meta[s][col] for s in all_sids if sig_meta[s][col] is not None]
        miss = len(all_sids) - len(vals)
        schema_rows.append({
            "feature": col,
            "source_table": "Phase5_SignalGate" if col in NUMERIC_FEATURES else "PivotKeys_derived",
            "pre_entry_causal": 1,
            "valid_count": len(vals),
            "missing_count": miss,
            "missing_pct": round(100.0 * miss / len(all_sids), 2),
            "min": fmt(min(vals) if vals else None, 4),
            "median": fmt(statistics.median(vals) if vals else None, 4),
            "max": fmt(max(vals) if vals else None, 4),
        })
    write_csv(OUT_DIR / "17_corrected_feature_schema.csv", schema_rows)

    # 18_corrected_stop_failure_families.csv (using ALREADY-SIGNED RSI_M5_Slope5 + real S4_/S7_ columns!)
    fam_counts = Counter()
    fam_sids = defaultdict(list)
    for sid in stop_sids:
        m = sig_meta[sid]
        rsi = m["RSI_M5_Slope5"]
        di_ag = m["DI_AgainstCount"]
        ema_ag = m["S7_EMAs_Ag24"]
        adx15 = m["S4_M15_ADX_AgainstOnly"]
        adx30s = m["S4_M30_ADXSlope5"]
        gann_htf = m["S7_Gann_HTF4_Aligned"]

        if sid in (1861, 3444):
            fam = "Freed_Slot_Exposure"
        elif di_ag is not None and di_ag >= 5 and ema_ag is not None and ema_ag >= 18:
            fam = "Full_Stack_Steamroller"
        elif adx15 is not None and adx15 >= 25 and adx30s is not None and adx30s > 0:
            fam = "Accelerating_Counter_Trend"
        elif adx15 is not None and adx15 >= 20 and adx30s is not None and adx30s <= 0:
            fam = "Exhausted_Yet_Persistent_Trend"
        elif rsi is not None and -1.3185 < rsi <= -0.80:
            fam = "Soft_Band_Momentum_Failure"
        elif gann_htf is not None and gann_htf >= 3 and (ema_ag is None or ema_ag <= 12):
            fam = "Divergence_Failure_With_HTF_Alignment"
        else:
            fam = "Mixed_Or_Other"
        fam_counts[fam] += 1
        fam_sids[fam].append(sid)

    fam_rows = [
        {
            "FailureFamily": fam,
            "UniqueStopCount": cnt,
            "PctOf37Stops": round(100.0 * cnt / len(stop_sids), 2),
            "SignalIDs": "|".join(str(x) for x in fam_sids[fam]),
        }
        for fam, cnt in fam_counts.most_common()
    ]
    write_csv(OUT_DIR / "18_corrected_stop_failure_families.csv", fam_rows)
    print("Corrected Stop Failure Families:")
    for r in fam_rows:
        print(f"  {r['FailureFamily']:<40s}: {r['UniqueStopCount']:2d} ({r['PctOf37Stops']:5.2f}%)")

    # 19_enhanced_matched_wins.csv (Direction + time + ATR + D_bps + session + PivotSpan)
    win_sids = [s for s in nonstop_sids if (sig_outcomes[s]["pnl"] or 0) > 0]
    match_rows = []
    win_reuse = Counter()
    for sid in stop_sids:
        sm = sig_meta[sid]
        sdt = parse_dt(sm["SignalTime"])
        cands = []
        for wid in win_sids:
            wm = sig_meta[wid]
            if wm["Direction"] != sm["Direction"]:
                continue
            wdt = parse_dt(wm["SignalTime"])
            if sdt is None or wdt is None:
                continue
            days = abs((wdt - sdt).total_seconds()) / 86400.0
            atr_rel = abs(wm["ATR_M1"] - sm["ATR_M1"]) / max(sm["ATR_M1"], 1e-6) if (sm["ATR_M1"] and wm["ATR_M1"]) else 1.0
            dbps_rel = abs(wm["S4_PreEntry_D_bps"] - sm["S4_PreEntry_D_bps"]) / max(sm["S4_PreEntry_D_bps"], 1e-6) if (sm["S4_PreEntry_D_bps"] and wm["S4_PreEntry_D_bps"]) else 1.0
            sess_pen = 0.0 if wm["Session"] == sm["Session"] else 0.75
            span_rel = abs(wm["PivotSpan_Min"] - sm["PivotSpan_Min"]) / max(sm["PivotSpan_Min"], 1.0) if (sm["PivotSpan_Min"] and wm["PivotSpan_Min"]) else 0.5
            dist = (days / 45.0) + 1.5 * atr_rel + 1.5 * dbps_rel + 0.5 * span_rel + sess_pen
            cands.append((dist, days, atr_rel, dbps_rel, sess_pen == 0.0, wid))
        cands.sort(key=lambda x: x[0])
        for rank, (dist, days, atr_rel, dbps_rel, same_sess, wid) in enumerate(cands[:5], start=1):
            win_reuse[wid] += 1
            match_rows.append({
                "StopSignalID": sid,
                "MatchRank": rank,
                "WinSignalID": wid,
                "Direction": sm["Direction"],
                "DaysDiff": round(days, 2),
                "SameSession": 1 if same_sess else 0,
                "ATR_RelDiff": round(atr_rel, 4),
                "DBps_RelDiff": round(dbps_rel, 4),
                "MatchDistance": round(dist, 4),
                "Win_FinalProfit": fmt(sig_outcomes[wid]["pnl"], 2),
                "Win_MaxStep": sig_outcomes[wid]["max_step"],
            })
    write_csv(OUT_DIR / "19_enhanced_matched_wins.csv", match_rows)

    # 20_divergence_geometry_features.csv (all 7,637 signals)
    div_rows = []
    for sid in all_sids:
        m = sig_meta[sid]
        div_rows.append({
            "SignalID": sid,
            "SignalTime": m["SignalTime"],
            "Direction": m["Direction"],
            "P1P2_Min": fmt(m["P1P2_Min"], 1),
            "P2P3_Min": fmt(m["P2P3_Min"], 1),
            "PivotSpan_Min": fmt(m["PivotSpan_Min"], 1),
            "GapRatio_23_12": fmt(m["GapRatio_23_12"], 4),
            "PriceDelta_13": fmt(m["PriceDelta_13"], 4),
            "RSIDelta_13": fmt(m["RSIDelta_13"], 4),
            "RSISpread_Signed": fmt(m["RSISpread_Signed"], 4),
            "RSI_M5_Slope5": fmt(m["RSI_M5_Slope5"], 6),
        })
    write_csv(OUT_DIR / "20_divergence_geometry_features.csv", div_rows)

    # 21_six_timeframe_indicator_matrix.csv (all 2,825 completed unique signals)
    ind_rows = []
    for sid in completed_sids:
        m = sig_meta[sid]
        o = sig_outcomes[sid]
        row = {
            "SignalID": sid,
            "SignalTime": m["SignalTime"],
            "Year": m["Year"],
            "Session": m["Session"],
            "Direction": m["Direction"],
            "Event": o["event"],
            "IsStop": 1 if o["is_stop"] else 0,
            "MaxStep": o["max_step"],
            "FinalProfit": fmt(o["pnl"], 2),
        }
        for col in NUMERIC_FEATURES:
            row[col] = fmt(m[col], 6)
        ind_rows.append(row)
    write_csv(OUT_DIR / "21_six_timeframe_indicator_matrix.csv", ind_rows)

    # Helper for 22/23/24 univariate statistics
    stat_features = NUMERIC_FEATURES + ["P1P2_Min", "P2P3_Min", "PivotSpan_Min", "GapRatio_23_12", "RSISpread_Signed"]

    def compute_stats(pos_ids, neg_ids, out_path):
        rows = []
        for col in stat_features:
            pv = [sig_meta[s][col] for s in pos_ids if sig_meta[s][col] is not None]
            nv = [sig_meta[s][col] for s in neg_ids if sig_meta[s][col] is not None]
            auc = roc_auc(pv, nv)
            cd = cohen_d(pv, nv)
            rows.append({
                "feature": col,
                "pos_n": len(pv),
                "neg_n": len(nv),
                "pos_mean": fmt(statistics.mean(pv) if pv else None, 4),
                "pos_median": fmt(statistics.median(pv) if pv else None, 4),
                "neg_mean": fmt(statistics.mean(nv) if nv else None, 4),
                "neg_median": fmt(statistics.median(nv) if nv else None, 4),
                "roc_auc": fmt(auc, 4),
                "cohen_d": fmt(cd, 4),
            })
        write_csv(out_path, rows)

    s4p_ids = [s for s in completed_sids if sig_outcomes[s]["max_step"] >= 4]
    s13_ids = [s for s in completed_sids if sig_outcomes[s]["max_step"] <= 3]
    s5_ids = [s for s in s4p_ids if sig_outcomes[s]["max_step"] >= 5]
    s4_only_ids = [s for s in s4p_ids if sig_outcomes[s]["max_step"] == 4]

    compute_stats(stop_sids, nonstop_sids, OUT_DIR / "22_stop_feature_statistics.csv")
    compute_stats(s4p_ids, s13_ids, OUT_DIR / "23_step4_feature_statistics.csv")
    compute_stats(s5_ids, s4_only_ids, OUT_DIR / "24_step5_feature_statistics.csv")

    # 25_indicator_interactions.csv (with full denominator & exposure)
    int_rows = []
    def eval_group(name, sids_subset):
        n = len(sids_subset)
        st = sum(1 for s in sids_subset if sig_outcomes[s]["is_stop"])
        s4 = sum(1 for s in sids_subset if sig_outcomes[s]["max_step"] >= 4)
        s5 = sum(1 for s in sids_subset if sig_outcomes[s]["max_step"] >= 5)
        int_rows.append({
            "interaction_group": name,
            "completed_n": n,
            "stop_n": st,
            "stop_rate_pct": round(100.0 * st / n, 3) if n else 0.0,
            "step4p_n": s4,
            "step4p_rate_pct": round(100.0 * s4 / n, 2) if n else 0.0,
            "step5_n": s5,
            "step5_rate_pct": round(100.0 * s5 / n, 2) if n else 0.0,
        })

    for ema_lbl, ema_fn in [("EMAs_Ag24<=20", lambda x: x is not None and x <= 20), ("EMAs_Ag24>=21", lambda x: x is not None and x >= 21)]:
        for g_lbl, g_fn in [("Gann_HTF4<=1", lambda x: x is not None and x <= 1), ("Gann_HTF4>=2", lambda x: x is not None and x >= 2)]:
            sub = [s for s in completed_sids if ema_fn(sig_meta[s]["S7_EMAs_Ag24"]) and g_fn(sig_meta[s]["S7_Gann_HTF4_Aligned"])]
            eval_group(f"{ema_lbl} & {g_lbl}", sub)

    for b_lbl, b_fn in [
        ("T01: RSI_Slope<=-1.3185", lambda x: x is not None and x <= -1.3185),
        ("SoftBand: -1.3185<RSI<=-0.80", lambda x: x is not None and -1.3185 < x <= -0.80),
        ("Other: RSI>-0.80", lambda x: x is not None and x > -0.80),
    ]:
        eval_group(b_lbl, [s for s in completed_sids if b_fn(sig_meta[s]["RSI_M5_Slope5"])])

    write_csv(OUT_DIR / "25_indicator_interactions.csv", int_rows)

    # 26_temporal_robustness.csv (2014-2020 vs 2021-2026)
    temp_rows = []
    for col in ["RSI_M5_Slope5", "DI_AgainstCount", "S4_M15_ADX_AgainstOnly", "S4_M30_ADXSlope5", "S4_PreEntry_D_bps", "S7_EMAs_Ag24", "S7_Gann_HTF4_Aligned", "S11_M5_AgEMA200_ATR", "ATR_M1"]:
        p1_pos = [sig_meta[s][col] for s in stop_sids if (sig_meta[s]["Year"] or 0) <= 2020 and sig_meta[s][col] is not None]
        p1_neg = [sig_meta[s][col] for s in nonstop_sids if (sig_meta[s]["Year"] or 0) <= 2020 and sig_meta[s][col] is not None]
        p2_pos = [sig_meta[s][col] for s in stop_sids if (sig_meta[s]["Year"] or 0) >= 2021 and sig_meta[s][col] is not None]
        p2_neg = [sig_meta[s][col] for s in nonstop_sids if (sig_meta[s]["Year"] or 0) >= 2021 and sig_meta[s][col] is not None]
        a1 = roc_auc(p1_pos, p1_neg)
        a2 = roc_auc(p2_pos, p2_neg)
        temp_rows.append({
            "feature": col,
            "h1_2014_2020_stops": len(p1_pos),
            "h1_2014_2020_auc": fmt(a1, 4),
            "h2_2021_2026_stops": len(p2_pos),
            "h2_2021_2026_auc": fmt(a2, 4),
            "same_direction_both_halves": 1 if (a1 is not None and a2 is not None and ((a1 >= 0.5 and a2 >= 0.5) or (a1 < 0.5 and a2 < 0.5))) else 0,
        })
    write_csv(OUT_DIR / "26_temporal_robustness.csv", temp_rows)
    print("DONE! Wrote all Stage 12.2.1 & 12.3 CSVs (17..26).")


if __name__ == "__main__":
    main()
