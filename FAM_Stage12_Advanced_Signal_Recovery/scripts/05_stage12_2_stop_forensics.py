#!/usr/bin/env python3
"""
Stage 12.2 — Independent Stop Forensics & Matched-Win Analysis.
Uses the 8 joined Stage 11 archives in /tmp/fam_s12_work/ (S11_D6! for D6).
No synthetic data; missing/invalid values are preserved as empty strings (never zero-filled).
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


def iter_csv(zf, name):
    with zf.open(name) as raw:
        ts = io.TextIOWrapper(raw, encoding="utf-8-sig", errors="replace", newline="")
        first = ts.readline()
        if not first.lower().startswith("sep="):
            ts = io.TextIOWrapper(zf.open(name), encoding="utf-8-sig", errors="replace", newline="")
        yield from csv.DictReader(ts)


def parse_float(v):
    if v is None or v == "":
        return None
    try:
        x = float(v)
        if math.isnan(x) or math.isinf(x):
            return None
        return x
    except ValueError:
        return None


def parse_dt(s):
    for fmt in ("%Y.%m.%d %H:%M:%S", "%Y.%m.%d %H:%M"):
        try:
            return datetime.strptime(s.strip(), fmt)
        except (ValueError, AttributeError):
            continue
    return None


def fmt(v, nd=4):
    if v is None:
        return ""
    if isinstance(v, float):
        return f"{v:.{nd}f}"
    return str(v)


def main():
    # Gather per-signal features & gate decisions across all 8 runs
    sig_meta = {}          # sig_id -> dict from SignalGate
    sig_gates = defaultdict(dict)  # sig_id -> {run: (gate, reason, setup_id)}
    sig_labels = defaultdict(dict) # sig_id -> {run: label_dict}
    sig_r35d = defaultdict(dict)   # sig_id -> {run: r35d_dict}
    sig_r36 = defaultdict(dict)    # sig_id -> {run: r36_dict}
    sig_png = defaultdict(dict)    # sig_id -> {run: png_path}
    unique_stops = set()
    all_wins = {}          # sig_id -> representative win record

    for run_id in RUNS:
        zpath = Path(f"/tmp/fam_s12_work/{run_id}_full.zip")
        with zipfile.ZipFile(zpath) as zf:
            names = zf.namelist()
            sg_name = next(n for n in names if "Phase5_SignalGate" in n)
            lbl_name = next(n for n in names if "RX_XAUUSD_RX_1388707200_XAUUSD_Labels.csv" in n)
            r35d_name = next(n for n in names if "FAM_R35D_" in n)
            r36_name = next(n for n in names if "FAM_R36B_FIX2_" in n)
            stop_pngs = [n for n in names if n.lower().endswith(".png") and "StopScreenshots" in n]

            png_by_setup = {}
            for p in stop_pngs:
                for part in Path(p).name.split("_"):
                    if part.startswith("S") and part[1:].isdigit():
                        png_by_setup[int(part[1:])] = p

            labels = {int(r["SetupID"]): r for r in iter_csv(zf, lbl_name) if r.get("SetupID")}
            r35d = {int(r["SetupID"]): r for r in iter_csv(zf, r35d_name) if r.get("SetupID")}
            r36 = {int(r["SetupID"]): r for r in iter_csv(zf, r36_name) if r.get("SetupID")}

            for row in iter_csv(zf, sg_name):
                sid_str = (row.get("SignalID") or "").strip()
                if not sid_str:
                    continue
                sig_id = int(sid_str)
                setup_id = int(row["SetupID"]) if (row.get("SetupID") or "").strip().isdigit() else 0
                gate = (row.get("GateDecision") or "").strip()
                reason = (row.get("RejectReason") or "").strip()

                if sig_id not in sig_meta:
                    sig_meta[sig_id] = {
                        "SignalID": sig_id,
                        "SignalTime": row.get("SignalTime", ""),
                        "Direction": (row.get("Direction") or "").strip(),
                        "PivotKeys": row.get("PivotKeys", ""),
                        "RSI_M5_Slope5": parse_float(row.get("RSI_M5_Slope5")),
                        "GannDirection": row.get("GannDirection", ""),
                        "GannAligned": parse_float(row.get("GannAligned")),
                        "DI_AgainstCount": parse_float(row.get("DI_AgainstCount")),
                        "DI_WithCount": parse_float(row.get("DI_WithCount")),
                        "ATR_M1": parse_float(row.get("ATR_M1")),
                        "ReferencePrice": parse_float(row.get("ReferencePrice")),
                        "M15_ADX_AgainstOnly": parse_float(row.get("M15_ADX_AgainstOnly")),
                        "M30_ADXSlope5": parse_float(row.get("M30_ADXSlope5")),
                        "D_bps": parse_float(row.get("D_bps")),
                        "EMAs_Ag24": parse_float(row.get("EMAs_Ag24")),
                        "HTF_PriceAgEMA200": parse_float(row.get("HTF_PriceAgEMA200")),
                        "Gann_HTF4": parse_float(row.get("Gann_HTF4")),
                    }

                sig_gates[sig_id][run_id] = (gate, reason, setup_id)

                if setup_id > 0 and setup_id in labels:
                    lbl = labels[setup_id]
                    sig_labels[sig_id][run_id] = lbl
                    if setup_id in r35d:
                        sig_r35d[sig_id][run_id] = r35d[setup_id]
                    if setup_id in r36:
                        sig_r36[sig_id][run_id] = r36[setup_id]
                    if setup_id in png_by_setup:
                        sig_png[sig_id][run_id] = png_by_setup[setup_id]

                    ev = (lbl.get("FinalEvent") or "").strip()
                    fin = (lbl.get("IsFinalized") or "").strip()
                    pnl = parse_float(lbl.get("FinalProfit"))
                    if fin == "1" and "STOP" in ev:
                        unique_stops.add(sig_id)
                    elif fin == "1" and ev not in ("EOT_OPEN", "") and pnl is not None and pnl > 0:
                        if sig_id not in all_wins:
                            all_wins[sig_id] = (run_id, lbl)

    unique_stops = sorted(unique_stops)
    print(f"Loaded {len(sig_meta)} signals, {len(unique_stops)} unique stops, {len(all_wins)} unique winning signals.")

    # Helper: classify failure family from observable pre-entry & stop traits
    def classify_family(sid, meta, accepted_runs):
        di_ag = meta["DI_AgainstCount"]
        ema_ag = meta["EMAs_Ag24"]
        gann_htf = meta["Gann_HTF4"]
        adx15 = meta["M15_ADX_AgainstOnly"]
        adx30s = meta["M30_ADXSlope5"]
        rsi_s = meta["RSI_M5_Slope5"]
        direction = meta["Direction"]
        signed_rsi = rsi_s if (rsi_s is not None and direction == "BUY") else (-rsi_s if rsi_s is not None else None)

        if sid in (1861, 3444):
            return "Freed_Slot_Exposure"
        if di_ag is not None and di_ag >= 5 and ema_ag is not None and ema_ag >= 18:
            return "Full_Stack_Steamroller"
        if adx15 is not None and adx15 >= 25 and adx30s is not None and adx30s > 0:
            return "Accelerating_Counter_Trend"
        if adx15 is not None and adx15 >= 20 and adx30s is not None and adx30s <= 0:
            return "Exhausted_Yet_Persistent_Trend"
        if gann_htf is not None and gann_htf >= 3 and (ema_ag is None or ema_ag <= 12):
            return "Divergence_Failure_With_HTF_Alignment"
        if signed_rsi is not None and signed_rsi > -1.3185:
            return "Soft_Band_Momentum_Failure"
        return "Mixed_Or_Other"

    # 10_all_37_unique_stop_forensics.csv & 13_stop_filter_decision_matrix.csv & 14_stop_failure_families.csv
    stop_rows = []
    matrix_rows = []
    family_counts = Counter()
    family_stops = defaultdict(list)

    for sid in unique_stops:
        meta = sig_meta[sid]
        accepted = [r for r in RUNS if sig_gates[sid].get(r, ("", "", 0))[2] > 0 and r in sig_labels[sid]]
        blocked = [r for r in RUNS if r not in accepted]
        rep_r = accepted[0]
        lbl = sig_labels[sid][rep_r]
        r35 = sig_r35d[sid].get(rep_r, {})
        r36 = sig_r36[sid].get(rep_r, {})
        fam = classify_family(sid, meta, accepted)
        family_counts[fam] += 1
        family_stops[fam].append(sid)

        stop_rows.append({
            "SignalID": sid,
            "SignalTime": meta["SignalTime"],
            "Direction": meta["Direction"],
            "AcceptedRuns": "|".join(accepted),
            "BlockedRuns": "|".join(blocked),
            "AcceptedCount": len(accepted),
            "SetupIDs": ";".join(f"{r}:{sig_gates[sid][r][2]}" for r in accepted),
            "FinalEvent": lbl.get("FinalEvent", ""),
            "FinalProfit": lbl.get("FinalProfit", ""),
            "MaxStep": lbl.get("MaxStep", ""),
            "CloseTime": lbl.get("CloseTime", ""),
            "IsCensored": lbl.get("IsCensored", ""),
            "RSI_M5_Slope5": fmt(meta["RSI_M5_Slope5"], 6),
            "GannAligned": fmt(meta["GannAligned"], 0),
            "DI_AgainstCount": fmt(meta["DI_AgainstCount"], 0),
            "M15_ADX_AgainstOnly": fmt(meta["M15_ADX_AgainstOnly"], 4),
            "M30_ADXSlope5": fmt(meta["M30_ADXSlope5"], 4),
            "D_bps": fmt(meta["D_bps"], 4),
            "EMAs_Ag24": fmt(meta["EMAs_Ag24"], 0),
            "HTF_PriceAgEMA200": fmt(meta["HTF_PriceAgEMA200"], 0),
            "Gann_HTF4": fmt(meta["Gann_HTF4"], 0),
            "ATR_M1": fmt(meta["ATR_M1"], 6),
            "ReferencePrice": fmt(meta["ReferencePrice"], 3),
            "R35D_MAEPrice": r35.get("MAEPriceFromFirstFill", ""),
            "R35D_MFEPrice": r35.get("MFEPriceFromFirstFill", ""),
            "R36_MinGross": r36.get("MinGross", ""),
            "R36_Status": r36.get("Status", ""),
            "FailureFamily": fam,
            "Screenshot": ";".join(f"{r}:{p}" for r, p in sig_png[sid].items()),
            "PivotKeys": meta["PivotKeys"],
        })

        mrow = {"SignalID": sid, "SignalTime": meta["SignalTime"], "Direction": meta["Direction"], "FailureFamily": fam}
        for r in RUNS:
            g, rsn, stp = sig_gates[sid].get(r, ("", "", 0))
            mrow[f"{r}_gate"] = g
            mrow[f"{r}_setup"] = stp if stp > 0 else ""
            mrow[f"{r}_reason"] = rsn
        matrix_rows.append(mrow)

    def write_csv(path, rows):
        with path.open("w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
            w.writeheader()
            w.writerows(rows)

    write_csv(OUT_DIR / "10_all_37_unique_stop_forensics.csv", stop_rows)
    write_csv(OUT_DIR / "13_stop_filter_decision_matrix.csv", matrix_rows)

    # 11_stop_matched_wins.csv (pre-entry similarity only: Direction, time proximity, ATR_M1/D_bps)
    win_records = []
    for wid, (wrun, wlbl) in all_wins.items():
        wm = sig_meta[wid]
        dt = parse_dt(wm["SignalTime"])
        win_records.append((wid, wrun, wm, dt))

    matched_rows = []
    win_reuse = Counter()
    for sid in unique_stops:
        sm = sig_meta[sid]
        sdt = parse_dt(sm["SignalTime"])
        candidates = []
        for wid, wrun, wm, wdt in win_records:
            if wm["Direction"] != sm["Direction"]:
                continue
            if sdt is None or wdt is None:
                continue
            days_diff = abs((wdt - sdt).total_seconds()) / 86400.0
            atr_s = sm["ATR_M1"]
            atr_w = wm["ATR_M1"]
            atr_rel = abs(atr_w - atr_s) / max(atr_s, 1e-6) if (atr_s is not None and atr_w is not None) else 1.0
            # Weighted pre-entry distance (time in 30-day units + relative ATR)
            dist = (days_diff / 30.0) + 2.0 * atr_rel
            candidates.append((dist, days_diff, atr_rel, wid, wrun, wm))
        candidates.sort(key=lambda x: x[0])
        for rank, (dist, days_diff, atr_rel, wid, wrun, wm) in enumerate(candidates[:5], start=1):
            win_reuse[wid] += 1
            wlbl = sig_labels[wid][wrun]
            matched_rows.append({
                "StopSignalID": sid,
                "MatchRank": rank,
                "WinSignalID": wid,
                "WinRun": wrun,
                "Direction": sm["Direction"],
                "StopTime": sm["SignalTime"],
                "WinTime": wm["SignalTime"],
                "DaysDiff": round(days_diff, 2),
                "Stop_ATR_M1": fmt(sm["ATR_M1"], 6),
                "Win_ATR_M1": fmt(wm["ATR_M1"], 6),
                "ATR_RelDiff": round(atr_rel, 4),
                "MatchDistance": round(dist, 4),
                "Win_FinalProfit": wlbl.get("FinalProfit", ""),
                "Win_MaxStep": wlbl.get("MaxStep", ""),
                "Stop_RSI_M5_Slope5": fmt(sm["RSI_M5_Slope5"], 6),
                "Win_RSI_M5_Slope5": fmt(wm["RSI_M5_Slope5"], 6),
                "Stop_GannAligned": fmt(sm["GannAligned"], 0),
                "Win_GannAligned": fmt(wm["GannAligned"], 0),
                "Stop_DI_AgainstCount": fmt(sm["DI_AgainstCount"], 0),
                "Win_DI_AgainstCount": fmt(wm["DI_AgainstCount"], 0),
            })

    write_csv(OUT_DIR / "11_stop_matched_wins.csv", matched_rows)

    # 12_stop_vs_win_comparative_features.csv
    feat_cols = ["RSI_M5_Slope5", "GannAligned", "DI_AgainstCount", "DI_WithCount", "ATR_M1"]
    comp_rows = []
    matched_wids = set(r["WinSignalID"] for r in matched_rows)
    for col in feat_cols:
        s_vals = [sig_meta[sid][col] for sid in unique_stops if sig_meta[sid][col] is not None]
        mw_vals = [sig_meta[wid][col] for wid in matched_wids if sig_meta[wid][col] is not None]
        aw_vals = [sig_meta[wid][col] for wid in all_wins if sig_meta[wid][col] is not None]
        comp_rows.append({
            "feature": col,
            "stop_n": len(s_vals),
            "stop_mean": fmt(statistics.mean(s_vals) if s_vals else None, 5),
            "stop_median": fmt(statistics.median(s_vals) if s_vals else None, 5),
            "matched_win_n": len(mw_vals),
            "matched_win_mean": fmt(statistics.mean(mw_vals) if mw_vals else None, 5),
            "matched_win_median": fmt(statistics.median(mw_vals) if mw_vals else None, 5),
            "all_win_n": len(aw_vals),
            "all_win_mean": fmt(statistics.mean(aw_vals) if aw_vals else None, 5),
            "all_win_median": fmt(statistics.median(aw_vals) if aw_vals else None, 5),
        })
    write_csv(OUT_DIR / "12_stop_vs_win_comparative_features.csv", comp_rows)

    # 14_stop_failure_families.csv
    fam_rows = []
    for fam, cnt in family_counts.most_common():
        sids = family_stops[fam]
        fam_rows.append({
            "FailureFamily": fam,
            "UniqueStopCount": cnt,
            "PctOf37Stops": round(100.0 * cnt / len(unique_stops), 2),
            "SignalIDs": "|".join(str(x) for x in sids),
        })
    write_csv(OUT_DIR / "14_stop_failure_families.csv", fam_rows)

    # 15_resistant_stops_deep_analysis.csv
    focus_ids = [6756, 1920, 7472, 1861, 3444, 3310, 5854]
    res_rows = [r for r in stop_rows if r["SignalID"] in focus_ids]
    write_csv(OUT_DIR / "15_resistant_stops_deep_analysis.csv", res_rows)

    # 16_freed_slot_stop_analysis.csv
    freed_rows = [r for r in matrix_rows if r["SignalID"] in (1861, 3444)]
    write_csv(OUT_DIR / "16_freed_slot_stop_analysis.csv", freed_rows)

    print(f"Wrote Stage 12.2 CSVs! Matched rows={len(matched_rows)}, unique matched wins={len(matched_wids)}, max reuse={max(win_reuse.values()) if win_reuse else 0}")


if __name__ == "__main__":
    main()
