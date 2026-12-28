#!/usr/bin/env python3
"""
Stage 12.5 — Multi-Objective Adaptive Filter Discovery.
Uses the 8 joined Stage 11 archives in /tmp/fam_s12_work/ (S11_D6! for D6).
Never fabricates outcomes for UNKNOWN signals; reports exact observed counts.
Produces results/37_*.csv through results/46_*.csv.
"""
import csv
import io
import math
import zipfile
from collections import defaultdict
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


def parse_bool_int(v):
    return (v or "").strip() in ("1", "true", "True", "TRUE", "YES", "PASS", "ALLOW")


def write_csv(path, rows):
    if not rows:
        return
    with path.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        w.writeheader()
        w.writerows(rows)


def main():
    # 1) Load full 7,637 SignalGate rows (features + S11_WouldPass_*) from R0_full.zip
    signals = {}
    with zipfile.ZipFile("/tmp/fam_s12_work/R0_full.zip") as zf:
        sg_name = next(n for n in zf.namelist() if "Phase5_SignalGate" in n)
        with zf.open(sg_name) as raw:
            ts = io.TextIOWrapper(raw, encoding="utf-8-sig", errors="replace", newline="")
            for r in csv.DictReader(ts):
                sid = int(r["SignalID"])
                signals[sid] = {
                    "SignalID": sid,
                    "SignalTime": r["SignalTime"],
                    "Direction": r["Direction"].strip(),
                    "RSI_M5_Slope5": parse_float(r.get("RSI_M5_Slope5")),
                    "GannAligned": parse_float(r.get("GannAligned")),
                    "DI_AgainstCount": parse_float(r.get("DI_AgainstCount")),
                    "S4_M15_ADX_AgainstOnly": parse_float(r.get("S4_M15_ADX_AgainstOnly")),
                    "S4_M30_ADXSlope5": parse_float(r.get("S4_M30_ADXSlope5")),
                    "S4_PreEntry_D_bps": parse_float(r.get("S4_PreEntry_D_bps")),
                    "S7_EMAs_Ag24": parse_float(r.get("S7_EMAs_Ag24")),
                    "S7_HTF_PriceAgEMA200": parse_float(r.get("S7_HTF_PriceAgEMA200")),
                    "S7_Gann_HTF4_Aligned": parse_float(r.get("S7_Gann_HTF4_Aligned")),
                    "S11_M5_AgEMA200_ATR": parse_float(r.get("S11_M5_AgEMA200_ATR")),
                    "wp_R0": parse_bool_int(r.get("S11_WouldPass_R0")),
                    "wp_HB5": parse_bool_int(r.get("S11_WouldPass_HB5")),
                    "wp_SOFT": parse_bool_int(r.get("S11_WouldPass_SOFT")),
                    "wp_B2": parse_bool_int(r.get("S11_WouldPass_B2")),
                    "wp_C2": parse_bool_int(r.get("S11_WouldPass_C2")),
                    "wp_B9": parse_bool_int(r.get("S11_WouldPass_B9")),
                    "wp_D6": parse_bool_int(r.get("S11_WouldPass_D6")),
                    "wp_D8": parse_bool_int(r.get("S11_WouldPass_D8")),
                }

    # 2) Load observed completed outcomes per run & unified observed map (first run priority = R0..D8, no synthetic outcomes)
    obs_by_run = defaultdict(dict)   # run -> sig_id -> outcome
    obs_any = {}                     # sig_id -> outcome
    r36_by_sig = {}                  # sig_id -> worst MinGross observed across real runs

    for run_id in RUNS:
        with zipfile.ZipFile(f"/tmp/fam_s12_work/{run_id}_full.zip") as zf:
            names = zf.namelist()
            sg_name = next(n for n in names if "Phase5_SignalGate" in n)
            lbl_name = next(n for n in names if "RX_XAUUSD_RX_1388707200_XAUUSD_Labels.csv" in n)
            r36_name = next(n for n in names if "FAM_R36B_FIX2_" in n)
            with zf.open(lbl_name) as raw:
                lbls = {int(r["SetupID"]): r for r in csv.DictReader(io.TextIOWrapper(raw, encoding="utf-8-sig", errors="replace", newline="")) if r.get("SetupID")}
            with zf.open(r36_name) as raw:
                r36s = {int(r["SetupID"]): r for r in csv.DictReader(io.TextIOWrapper(raw, encoding="utf-8-sig", errors="replace", newline="")) if r.get("SetupID")}
            with zf.open(sg_name) as raw:
                for r in csv.DictReader(io.TextIOWrapper(raw, encoding="utf-8-sig", errors="replace", newline="")):
                    sid = int(r["SignalID"])
                    stp = int(r["SetupID"]) if (r.get("SetupID") or "").strip().isdigit() else 0
                    if stp > 0 and stp in lbls:
                        l = lbls[stp]
                        ev = (l.get("FinalEvent") or "").strip()
                        fin = (l.get("IsFinalized") or "").strip()
                        if fin == "1" and ev not in ("EOT_OPEN", ""):
                            pnl = parse_float(l.get("FinalProfit")) or 0.0
                            ms = int(float(l.get("MaxStep") or 0))
                            ct = (l.get("CloseTime") or "").strip()
                            o = {
                                "run": run_id,
                                "event": ev,
                                "is_stop": "STOP" in ev,
                                "is_win": ("STOP" not in ev) and (pnl > 0),
                                "pnl": pnl,
                                "max_step": ms,
                                "close_time": ct,
                            }
                            obs_by_run[run_id][sid] = o
                            if sid not in obs_any:
                                obs_any[sid] = o
                            if stp in r36s:
                                mg = parse_float(r36s[stp].get("MinGross"))
                                if mg is not None:
                                    if sid not in r36_by_sig or mg < r36_by_sig[sid]:
                                        r36_by_sig[sid] = mg

    r0_win_set = {sid for sid, o in obs_by_run["R0"].items() if o["is_win"]}
    all_sids = sorted(signals)

    # 37_full_causal_feature_audit.csv
    causal_cols = [
        "RSI_M5_Slope5", "GannAligned", "DI_AgainstCount", "S4_M15_ADX_AgainstOnly",
        "S4_M30_ADXSlope5", "S4_PreEntry_D_bps", "S7_EMAs_Ag24", "S7_HTF_PriceAgEMA200",
        "S7_Gann_HTF4_Aligned", "S11_M5_AgEMA200_ATR",
    ]
    audit_rows = []
    for c in causal_cols:
        valid = sum(1 for s in all_sids if signals[s][c] is not None)
        audit_rows.append({
            "feature": c,
            "causal_pre_entry": 1,
            "valid_in_7637": valid,
            "missing_in_7637": len(all_sids) - valid,
            "valid_in_observed_2824": sum(1 for s in obs_any if signals[s][c] is not None),
        })
    write_csv(OUT_DIR / "37_full_causal_feature_audit.csv", audit_rows)

    # 38_signal_recovery_cohorts.csv (reproducing Section C1, C2, C4)
    def soft_band(s):
        v = s["RSI_M5_Slope5"]
        return v is not None and -1.3185 < v <= -0.80

    def cohort_stats(name, sids):
        obs = [s for s in sids if s in obs_any]
        wins = sum(1 for s in obs if obs_any[s]["is_win"])
        stops = sum(1 for s in obs if obs_any[s]["is_stop"])
        s4p = sum(1 for s in obs if obs_any[s]["max_step"] >= 4)
        s5 = sum(1 for s in obs if obs_any[s]["max_step"] >= 5)
        net = sum(obs_any[s]["pnl"] for s in obs)
        return {
            "cohort": name,
            "raw_signals": len(sids),
            "observed_completed": len(obs),
            "unknown": len(sids) - len(obs),
            "wins": wins,
            "stops": stops,
            "step4p_pct": round(100.0 * s4p / len(obs), 2) if obs else 0.0,
            "step5_pct": round(100.0 * s5 / len(obs), 2) if obs else 0.0,
            "net_usd": round(net, 2),
        }

    d8_extra_b2 = [s for s in obs_by_run["D8"] if s not in obs_by_run["B2"]]
    d6_extra_d8 = [s for s in obs_by_run["D6"] if s not in obs_by_run["D8"]]
    cohorts = [
        cohort_stats("C1: D8_minus_B2 & SoftBand & Gann_HTF4>=2", [s for s in d8_extra_b2 if soft_band(signals[s]) and (signals[s]["S7_Gann_HTF4_Aligned"] or 0) >= 2]),
        cohort_stats("C2: D8_minus_B2 & SoftBand & EMAs>=21 & Gann_HTF4>=1", [s for s in d8_extra_b2 if soft_band(signals[s]) and (signals[s]["S7_EMAs_Ag24"] or 0) >= 21 and (signals[s]["S7_Gann_HTF4_Aligned"] or 0) >= 1]),
        cohort_stats("C3a: D8_minus_B2 & SoftBand & EMAs<=20 & Gann_HTF4==0", [s for s in d8_extra_b2 if soft_band(signals[s]) and (signals[s]["S7_EMAs_Ag24"] or 0) <= 20 and (signals[s]["S7_Gann_HTF4_Aligned"] or 0) == 0]),
        cohort_stats("C4: D6_minus_D8 (all exclusive)", d6_extra_d8),
        cohort_stats("C4a: D6_minus_D8 & Gann_HTF4>=2", [s for s in d6_extra_d8 if (signals[s]["S7_Gann_HTF4_Aligned"] or 0) >= 2]),
        cohort_stats("C4b: D6_minus_D8 & DI_Ag<=4", [s for s in d6_extra_d8 if (signals[s]["DI_AgainstCount"] or 99) <= 4]),
    ]
    write_csv(OUT_DIR / "38_signal_recovery_cohorts.csv", cohorts)
    print("Recovery Cohorts:")
    for c in cohorts:
        print(f"  {c['cohort']:<55s} | obs={c['observed_completed']:3d} W={c['wins']:3d} S={c['stops']:2d} Net={c['net_usd']:7.2f}")

    # 39_candidate_preregistration.csv (18 transparent, stateless candidates across 3 families)
    def make_candidates():
        return [
            # References (exact real MT5 WouldPass)
            ("REF_R0", "Reference", "S11_WouldPass_R0", lambda s: s["wp_R0"]),
            ("REF_B9", "Reference", "S11_WouldPass_B9", lambda s: s["wp_B9"]),
            ("REF_B2", "Reference", "S11_WouldPass_B2", lambda s: s["wp_B2"]),
            ("REF_C2", "Reference", "S11_WouldPass_C2", lambda s: s["wp_C2"]),
            ("REF_D6", "Reference", "S11_WouldPass_D6", lambda s: s["wp_D6"]),
            ("REF_D8", "Reference", "S11_WouldPass_D8", lambda s: s["wp_D8"]),
            # Conservative family (around B9)
            ("CON_B9_M30SLOPE", "Conservative", "B9 AND (M30_ADXSlope5 <= 0.5)", lambda s: s["wp_B9"] and (s["S4_M30_ADXSlope5"] is not None and s["S4_M30_ADXSlope5"] <= 0.5)),
            ("CON_B9_DIAG5", "Conservative", "B9 AND (DI_AgainstCount <= 5)", lambda s: s["wp_B9"] and (s["DI_AgainstCount"] is not None and s["DI_AgainstCount"] <= 5)),
            ("CON_B9_GANN_REC", "Conservative", "B9 OR (D8 AND SoftBand AND Gann_HTF4>=2)", lambda s: s["wp_B9"] or (s["wp_D8"] and soft_band(s) and (s["S7_Gann_HTF4_Aligned"] or 0) >= 2)),
            ("CON_B9_EMAGANN", "Conservative", "B9 OR (D8 AND SoftBand AND EMAs_Ag24>=21 AND Gann_HTF4>=1)", lambda s: s["wp_B9"] or (s["wp_D8"] and soft_band(s) and (s["S7_EMAs_Ag24"] or 0) >= 21 and (s["S7_Gann_HTF4_Aligned"] or 0) >= 1)),
            # Balanced family (around B2 + targeted recovery)
            ("BAL_B2_GANN2", "Balanced", "B2 OR (D8 AND SoftBand AND Gann_HTF4>=2)", lambda s: s["wp_B2"] or (s["wp_D8"] and soft_band(s) and (s["S7_Gann_HTF4_Aligned"] or 0) >= 2)),
            ("BAL_B2_EMAGANN", "Balanced", "B2 OR (D8 AND SoftBand AND EMAs_Ag24>=21 AND Gann_HTF4>=1)", lambda s: s["wp_B2"] or (s["wp_D8"] and soft_band(s) and (s["S7_EMAs_Ag24"] or 0) >= 21 and (s["S7_Gann_HTF4_Aligned"] or 0) >= 1)),
            ("BAL_B2_BOTH", "Balanced", "B2 OR (D8 AND SoftBand AND (Gann_HTF4>=2 OR (EMAs_Ag24>=21 AND Gann_HTF4>=1)))", lambda s: s["wp_B2"] or (s["wp_D8"] and soft_band(s) and ((s["S7_Gann_HTF4_Aligned"] or 0) >= 2 or ((s["S7_EMAs_Ag24"] or 0) >= 21 and (s["S7_Gann_HTF4_Aligned"] or 0) >= 1)))),
            ("BAL_B2_GANN2_M30", "Balanced", "(B2 OR (D8 AND SoftBand AND Gann_HTF4>=2)) AND (M30_ADXSlope5 <= 1.0)", lambda s: (s["wp_B2"] or (s["wp_D8"] and soft_band(s) and (s["S7_Gann_HTF4_Aligned"] or 0) >= 2)) and (s["S4_M30_ADXSlope5"] is not None and s["S4_M30_ADXSlope5"] <= 1.0)),
            ("BAL_C2_GANN2", "Balanced", "C2 OR (D8 AND SoftBand AND Gann_HTF4>=2)", lambda s: s["wp_C2"] or (s["wp_D8"] and soft_band(s) and (s["S7_Gann_HTF4_Aligned"] or 0) >= 2)),
            # High Recovery family (near D8/D6, pruning worst tail risk)
            ("REC_D8_NO_BADSOFT", "High_Recovery", "D8 AND NOT (SoftBand AND EMAs_Ag24<=20 AND Gann_HTF4==0)", lambda s: s["wp_D8"] and not (soft_band(s) and (s["S7_EMAs_Ag24"] or 0) <= 20 and (s["S7_Gann_HTF4_Aligned"] or 0) == 0)),
            ("REC_D8_NO_STEAM", "High_Recovery", "D8 AND NOT (EMAs_Ag24>=21 AND Gann_HTF4==0)", lambda s: s["wp_D8"] and not ((s["S7_EMAs_Ag24"] or 0) >= 21 and (s["S7_Gann_HTF4_Aligned"] or 0) == 0)),
            ("REC_D6_PRUNE", "High_Recovery", "D6 AND NOT (SoftBand AND DI_AgainstCount>=5 AND Gann_HTF4<=1)", lambda s: s["wp_D6"] and not (soft_band(s) and (s["DI_AgainstCount"] or 0) >= 5 and (s["S7_Gann_HTF4_Aligned"] or 0) <= 1)),
        ]

    cands = make_candidates()
    write_csv(
        OUT_DIR / "39_candidate_preregistration.csv",
        [{"candidate_id": cid, "family": fam, "rule": rule} for cid, fam, rule, _ in cands],
    )

    # 40_all_candidate_metrics.csv, 43_stop_capture, 44_unknown_ledger
    metric_rows = []
    stop_cap_rows = []
    unk_rows = []
    cand_pass_map = {}

    for cid, fam, rule, fn in cands:
        passed = [s for s in all_sids if fn(signals[s])]
        cand_pass_map[cid] = set(passed)
        obs = [s for s in passed if s in obs_any]
        unk = len(passed) - len(obs)
        wins = sum(1 for s in obs if obs_any[s]["is_win"])
        stops = [s for s in obs if obs_any[s]["is_stop"]]
        loss_tp = sum(1 for s in obs if (not obs_any[s]["is_stop"]) and (not obs_any[s]["is_win"]))
        r0_ret = sum(1 for s in obs if s in r0_win_set)
        new_w = wins - r0_ret
        lost_w = len(r0_win_set) - r0_ret
        s4p = sum(1 for s in obs if obs_any[s]["max_step"] >= 4)
        s5 = sum(1 for s in obs if obs_any[s]["max_step"] >= 5)
        gross_w = sum(obs_any[s]["pnl"] for s in obs if obs_any[s]["pnl"] > 0)
        gross_l = sum(abs(obs_any[s]["pnl"]) for s in obs if obs_any[s]["pnl"] < 0)
        net = gross_w - gross_l
        pf = gross_w / gross_l if gross_l > 0 else 0.0

        # Balance DD by deterministic CloseTime + SignalID
        curve = sorted((obs_any[s]["close_time"], s, obs_any[s]["pnl"]) for s in obs)
        eq = peak = max_dd = 0.0
        for _, _, p in curve:
            eq += p
            if eq > peak:
                peak = eq
            if peak - eq > max_dd:
                max_dd = peak - eq

        r36_vals = [r36_by_sig[s] for s in stops if s in r36_by_sig]
        metric_rows.append({
            "candidate_id": cid,
            "family": fam,
            "raw_accepted": len(passed),
            "observed_completed": len(obs),
            "unknown": unk,
            "wins": wins,
            "r0_wins_retained": r0_ret,
            "new_wins": new_w,
            "lost_r0_wins": lost_w,
            "loss_tp": loss_tp,
            "stops": len(stops),
            "stop_rate_pct": round(100.0 * len(stops) / len(obs), 3) if obs else 0.0,
            "step4p_pct": round(100.0 * s4p / len(obs), 2) if obs else 0.0,
            "step5_pct": round(100.0 * s5 / len(obs), 2) if obs else 0.0,
            "p_s5_given_s4_pct": round(100.0 * s5 / s4p, 2) if s4p else 0.0,
            "net_usd": round(net, 2),
            "pf": round(pf, 3),
            "bal_dd_usd": round(max_dd, 2),
            "r36_ge900": sum(1 for x in r36_vals if x <= -900),
            "r36_worst": round(min(r36_vals), 2) if r36_vals else 0.0,
        })
        stop_cap_rows.append({
            "candidate_id": cid,
            "stops_count": len(stops),
            "stop_signal_ids": "|".join(str(x) for x in stops),
        })
        unk_rows.append({
            "candidate_id": cid,
            "raw_accepted": len(passed),
            "observed_completed": len(obs),
            "unknown_count": unk,
            "unknown_pct": round(100.0 * unk / len(passed), 2) if passed else 0.0,
        })

    write_csv(OUT_DIR / "40_all_candidate_metrics.csv", metric_rows)
    write_csv(OUT_DIR / "43_candidate_stop_capture_matrix.csv", stop_cap_rows)
    write_csv(OUT_DIR / "44_unknown_and_concurrency_ledger.csv", unk_rows)

    # 42_multiobjective_pareto_frontier.csv (wins↑, stops↓, step4p_pct↓, net_usd↑)
    pareto_rows = []
    for a in metric_rows:
        dominated = False
        for b in metric_rows:
            if a["candidate_id"] == b["candidate_id"]:
                continue
            ge_all = (
                b["wins"] >= a["wins"]
                and b["stops"] <= a["stops"]
                and b["step4p_pct"] <= a["step4p_pct"]
                and b["net_usd"] >= a["net_usd"]
            )
            gt_one = (
                b["wins"] > a["wins"]
                or b["stops"] < a["stops"]
                or b["step4p_pct"] < a["step4p_pct"]
                or b["net_usd"] > a["net_usd"]
            )
            if ge_all and gt_one:
                dominated = True
                break
        if not dominated:
            pareto_rows.append(a)
    write_csv(OUT_DIR / "42_multiobjective_pareto_frontier.csv", pareto_rows)

    # 46_shortlisted_candidates.csv (top 5 non-reference candidates)
    picks = ["CON_B9_GANN_REC", "CON_B9_EMAGANN", "BAL_B2_BOTH", "REC_D8_NO_BADSOFT", "REC_D6_PRUNE"]
    short_rows = [r for r in metric_rows if r["candidate_id"] in picks]
    write_csv(OUT_DIR / "46_shortlisted_candidates.csv", short_rows)

    # 41_candidate_signal_decisions.csv (shortlisted 5 candidates on all 7,637 signals)
    dec_rows = []
    for s in all_sids:
        row = {"SignalID": s}
        for cid in picks:
            row[cid] = 1 if s in cand_pass_map[cid] else 0
        dec_rows.append(row)
    write_csv(OUT_DIR / "41_candidate_signal_decisions.csv", dec_rows)

    # 45_threshold_sensitivity.csv (soft-band Gann threshold sweep on B2 + D8)
    sens_rows = []
    for g_th in (0, 1, 2, 3, 4):
        passed = [s for s in all_sids if signals[s]["wp_B2"] or (signals[s]["wp_D8"] and soft_band(signals[s]) and (signals[s]["S7_Gann_HTF4_Aligned"] or 0) >= g_th)]
        obs = [s for s in passed if s in obs_any]
        wins = sum(1 for s in obs if obs_any[s]["is_win"])
        stops = sum(1 for s in obs if obs_any[s]["is_stop"])
        net = sum(obs_any[s]["pnl"] for s in obs)
        sens_rows.append({
            "parameter": "Gann_HTF4_threshold_in_B2_plus_D8Soft",
            "threshold": g_th,
            "observed_completed": len(obs),
            "wins": wins,
            "stops": stops,
            "net_usd": round(net, 2),
        })
    write_csv(OUT_DIR / "45_threshold_sensitivity.csv", sens_rows)

    print("\nShortlisted 5 Candidates:")
    for r in short_rows:
        print(
            f"  {r['candidate_id']:<20s} ({r['family']:<13s}) | Obs={r['observed_completed']:4d} W={r['wins']:4d} "
            f"S={r['stops']:2d} S4+={r['step4p_pct']:5.2f}% S5={r['step5_pct']:4.2f}% Net={r['net_usd']:7.2f} PF={r['pf']:.3f} UNK={r['unknown']}"
        )


if __name__ == "__main__":
    main()
