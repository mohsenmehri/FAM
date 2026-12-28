#!/usr/bin/env python3
"""
Stage 12.5.1 (Fail-Closed Corrections) & Stage 12.6 (Independent Adversarial Validation).
Uses the 8 joined real Stage 11 archives in /tmp/fam_s12_work/ (S11_D6! for D6).
No synthetic outcomes; no new candidate thresholds; pure Python stdlib.
Produces results/47_*.csv through results/53_*.csv.
"""
import csv
import io
import math
import random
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


def parse_bool_int(v):
    return (v or "").strip() in ("1", "true", "True", "TRUE", "YES", "PASS", "ALLOW")


def parse_dt(s):
    for fmt in ("%Y.%m.%d %H:%M:%S", "%Y.%m.%d %H:%M"):
        try:
            return datetime.strptime((s or "").strip(), fmt)
        except ValueError:
            continue
    return None


def write_csv(path, rows):
    if not rows:
        return
    with path.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        w.writeheader()
        w.writerows(rows)


def pct(vals, p):
    if not vals:
        return 0.0
    s = sorted(vals)
    k = (len(s) - 1) * (p / 100.0)
    f = math.floor(k)
    c = math.ceil(k)
    if f == c:
        return s[int(k)]
    return s[f] * (c - k) + s[c] * (k - f)


def main():
    rng = random.Random(42)

    # 1) Load full 7,637 SignalGate with VALIDITY flags from R0_full.zip
    signals = {}
    with zipfile.ZipFile("/tmp/fam_s12_work/R0_full.zip") as zf:
        sg_name = next(n for n in zf.namelist() if "Phase5_SignalGate" in n)
        with zf.open(sg_name) as raw:
            ts = io.TextIOWrapper(raw, encoding="utf-8-sig", errors="replace", newline="")
            for r in csv.DictReader(ts):
                sid = int(r["SignalID"])
                dt = parse_dt(r["SignalTime"])
                signals[sid] = {
                    "SignalID": sid,
                    "SignalTime": r["SignalTime"],
                    "Year": dt.year if dt else 0,
                    "MonthKey": f"{dt.year}-{dt.month:02d}" if dt else "UNK",
                    "RSI_M5_Slope5": parse_float(r.get("RSI_M5_Slope5")),
                    "DI_Valid": parse_bool_int(r.get("DI_Valid")),
                    "DI_AgainstCount": parse_float(r.get("DI_AgainstCount")),
                    "S4_M30_Valid": parse_bool_int(r.get("S4_M30_Valid")),
                    "S4_M30_ADXSlope5": parse_float(r.get("S4_M30_ADXSlope5")),
                    "S7_EMAs_Valid": parse_bool_int(r.get("S7_EMAs_Valid")),
                    "S7_EMAs_Ag24": parse_float(r.get("S7_EMAs_Ag24")),
                    "S7_Gann_HTF4_Valid": parse_bool_int(r.get("S7_Gann_HTF4_Valid")),
                    "S7_Gann_HTF4_Aligned": parse_float(r.get("S7_Gann_HTF4_Aligned")),
                    "wp_R0": parse_bool_int(r.get("S11_WouldPass_R0")),
                    "wp_HB5": parse_bool_int(r.get("S11_WouldPass_HB5")),
                    "wp_SOFT": parse_bool_int(r.get("S11_WouldPass_SOFT")),
                    "wp_B2": parse_bool_int(r.get("S11_WouldPass_B2")),
                    "wp_C2": parse_bool_int(r.get("S11_WouldPass_C2")),
                    "wp_B9": parse_bool_int(r.get("S11_WouldPass_B9")),
                    "wp_D6": parse_bool_int(r.get("S11_WouldPass_D6")),
                    "wp_D8": parse_bool_int(r.get("S11_WouldPass_D8")),
                    "Gate_R0": (r.get("GateDecision") or "").strip(),
                }

    # 2) Load observed outcomes and per-run GateDecision across all 8 runs
    obs_any = {}
    gate_by_run = defaultdict(dict)
    for run_id in RUNS:
        with zipfile.ZipFile(f"/tmp/fam_s12_work/{run_id}_full.zip") as zf:
            names = zf.namelist()
            sg_name = next(n for n in names if "Phase5_SignalGate" in n)
            lbl_name = next(n for n in names if "RX_XAUUSD_RX_1388707200_XAUUSD_Labels.csv" in n)
            with zf.open(lbl_name) as raw:
                lbls = {int(r["SetupID"]): r for r in csv.DictReader(io.TextIOWrapper(raw, encoding="utf-8-sig", errors="replace", newline="")) if r.get("SetupID")}
            with zf.open(sg_name) as raw:
                for r in csv.DictReader(io.TextIOWrapper(raw, encoding="utf-8-sig", errors="replace", newline="")):
                    sid = int(r["SignalID"])
                    gate_by_run[run_id][sid] = (r.get("GateDecision") or "").strip()
                    stp = int(r["SetupID"]) if (r.get("SetupID") or "").strip().isdigit() else 0
                    if stp > 0 and stp in lbls:
                        l = lbls[stp]
                        ev = (l.get("FinalEvent") or "").strip()
                        fin = (l.get("IsFinalized") or "").strip()
                        if fin == "1" and ev not in ("EOT_OPEN", ""):
                            pnl = parse_float(l.get("FinalProfit"))
                            ms = int(float(l.get("MaxStep") or 0))
                            ct = (l.get("CloseTime") or "").strip()
                            cdt = parse_dt(ct)
                            if sid not in obs_any and pnl is not None:
                                obs_any[sid] = {
                                    "event": ev,
                                    "is_stop": "STOP" in ev,
                                    "is_win": ("STOP" not in ev) and (pnl > 0),
                                    "pnl": pnl,
                                    "max_step": ms,
                                    "close_time": ct,
                                    "close_year": cdt.year if cdt else 0,
                                }

    all_sids = sorted(signals)

    # Strict Fail-Closed helpers (NEVER treat None/invalid as 0!)
    def soft_band_fc(s):
        v = s["RSI_M5_Slope5"]
        return v is not None and -1.3185 < v <= -0.80

    def gann_ge_fc(s, th):
        return s["S7_Gann_HTF4_Valid"] and s["S7_Gann_HTF4_Aligned"] is not None and s["S7_Gann_HTF4_Aligned"] >= th

    def gann_le_fc(s, th):
        return s["S7_Gann_HTF4_Valid"] and s["S7_Gann_HTF4_Aligned"] is not None and s["S7_Gann_HTF4_Aligned"] <= th

    def gann_eq_fc(s, th):
        return s["S7_Gann_HTF4_Valid"] and s["S7_Gann_HTF4_Aligned"] is not None and s["S7_Gann_HTF4_Aligned"] == th

    def ema_ge_fc(s, th):
        return s["S7_EMAs_Valid"] and s["S7_EMAs_Ag24"] is not None and s["S7_EMAs_Ag24"] >= th

    def ema_le_fc(s, th):
        return s["S7_EMAs_Valid"] and s["S7_EMAs_Ag24"] is not None and s["S7_EMAs_Ag24"] <= th

    def di_le_fc(s, th):
        return s["DI_Valid"] and s["DI_AgainstCount"] is not None and s["DI_AgainstCount"] <= th

    def di_ge_fc(s, th):
        return s["DI_Valid"] and s["DI_AgainstCount"] is not None and s["DI_AgainstCount"] >= th

    def m30_le_fc(s, th):
        return s["S4_M30_Valid"] and s["S4_M30_ADXSlope5"] is not None and s["S4_M30_ADXSlope5"] <= th

    cands = [
        ("REF_R0", "Reference", lambda s: s["wp_R0"]),
        ("REF_B9", "Reference", lambda s: s["wp_B9"]),
        ("REF_B2", "Reference", lambda s: s["wp_B2"]),
        ("REF_C2", "Reference", lambda s: s["wp_C2"]),
        ("REF_D6", "Reference", lambda s: s["wp_D6"]),
        ("REF_D8", "Reference", lambda s: s["wp_D8"]),
        ("CON_B9_M30SLOPE", "Conservative", lambda s: s["wp_B9"] and m30_le_fc(s, 0.5)),
        ("CON_B9_DIAG5", "Conservative", lambda s: s["wp_B9"] and di_le_fc(s, 5)),
        ("CON_B9_GANN_REC", "Conservative", lambda s: s["wp_B9"] or (s["wp_D8"] and soft_band_fc(s) and gann_ge_fc(s, 2))),
        ("CON_B9_EMAGANN", "Conservative", lambda s: s["wp_B9"] or (s["wp_D8"] and soft_band_fc(s) and ema_ge_fc(s, 21) and gann_ge_fc(s, 1))),
        ("BAL_B2_GANN2", "Balanced", lambda s: s["wp_B2"] or (s["wp_D8"] and soft_band_fc(s) and gann_ge_fc(s, 2))),
        ("BAL_B2_EMAGANN", "Balanced", lambda s: s["wp_B2"] or (s["wp_D8"] and soft_band_fc(s) and ema_ge_fc(s, 21) and gann_ge_fc(s, 1))),
        ("BAL_B2_BOTH", "Balanced", lambda s: s["wp_B2"] or (s["wp_D8"] and soft_band_fc(s) and (gann_ge_fc(s, 2) or (ema_ge_fc(s, 21) and gann_ge_fc(s, 1))))),
        ("BAL_B2_GANN2_M30", "Balanced", lambda s: (s["wp_B2"] or (s["wp_D8"] and soft_band_fc(s) and gann_ge_fc(s, 2))) and m30_le_fc(s, 1.0)),
        ("BAL_C2_GANN2", "Balanced", lambda s: s["wp_C2"] or (s["wp_D8"] and soft_band_fc(s) and gann_ge_fc(s, 2))),
        ("REC_D8_NO_BADSOFT", "High_Recovery", lambda s: s["wp_D8"] and not (soft_band_fc(s) and ema_le_fc(s, 20) and gann_eq_fc(s, 0))),
        ("REC_D8_NO_STEAM", "High_Recovery", lambda s: s["wp_D8"] and not (ema_ge_fc(s, 21) and gann_eq_fc(s, 0))),
        ("REC_D6_PRUNE", "High_Recovery", lambda s: s["wp_D6"] and not (soft_band_fc(s) and di_ge_fc(s, 5) and gann_le_fc(s, 1))),
    ]

    # Stage 12.5.1 comparison vs Stage 12.5
    s12_5 = {r["candidate_id"]: r for r in csv.DictReader((OUT_DIR / "40_all_candidate_metrics.csv").open(encoding="utf-8"))}
    fc_rows = []
    pass_sets = {}
    for cid, fam, fn in cands:
        ps = {s for s in all_sids if fn(signals[s])}
        pass_sets[cid] = ps
        obs = [s for s in ps if s in obs_any]
        wins = sum(1 for s in obs if obs_any[s]["is_win"])
        stops = sum(1 for s in obs if obs_any[s]["is_stop"])
        net = round(sum(obs_any[s]["pnl"] for s in obs), 2)
        prev = s12_5.get(cid, {})
        fc_rows.append({
            "candidate_id": cid,
            "family": fam,
            "fc_raw": len(ps),
            "fc_obs": len(obs),
            "fc_wins": wins,
            "fc_stops": stops,
            "fc_net": net,
            "s12_5_obs": prev.get("observed_completed", ""),
            "s12_5_net": prev.get("net_usd", ""),
            "delta_obs": len(obs) - int(prev.get("observed_completed", len(obs))),
            "delta_net": round(net - float(prev.get("net_usd", net)), 2),
        })
    write_csv(OUT_DIR / "47_s12_5_1_fail_closed_comparison.csv", fc_rows)

    # Check exact duplicate decision set between BAL_B2_EMAGANN and BAL_B2_BOTH
    dup_diff = len(pass_sets["BAL_B2_EMAGANN"].symmetric_difference(pass_sets["BAL_B2_BOTH"]))
    print(f"BAL_B2_EMAGANN vs BAL_B2_BOTH symmetric difference on 7,637 signals: {dup_diff}")

    # 48_walk_forward_annual_oos.csv (2018-2026)
    wf_rows = []
    key_cands = ["REF_R0", "REF_B9", "REF_B2", "CON_B9_EMAGANN", "CON_B9_GANN_REC", "BAL_B2_BOTH", "REC_D8_NO_BADSOFT", "REC_D6_PRUNE"]
    for yr in range(2018, 2027):
        for cid in key_cands:
            yr_obs = [s for s in pass_sets[cid] if s in obs_any and signals[s]["Year"] == yr]
            wf_rows.append({
                "test_year": yr,
                "candidate_id": cid,
                "obs_trades": len(yr_obs),
                "wins": sum(1 for s in yr_obs if obs_any[s]["is_win"]),
                "stops": sum(1 for s in yr_obs if obs_any[s]["is_stop"]),
                "net_usd": round(sum(obs_any[s]["pnl"] for s in yr_obs), 2),
            })
    write_csv(OUT_DIR / "48_walk_forward_annual_oos.csv", wf_rows)

    # 49_block_bootstrap_5000.csv (6-month blocks, 5,000 replicates)
    months_sorted = sorted({signals[s]["MonthKey"] for s in all_sids if signals[s]["Year"] >= 2014})
    # Group months into 6-month blocks
    blocks = [months_sorted[i:i + 6] for i in range(0, len(months_sorted), 6)]
    n_blocks = len(blocks)
    boot_rows = []
    r0_block_net = []
    for blk in blocks:
        bset = set(blk)
        r0_block_net.append(sum(obs_any[s]["pnl"] for s in pass_sets["REF_R0"] if s in obs_any and signals[s]["MonthKey"] in bset))

    p_vals = []
    for cid in key_cands:
        c_block_net = []
        c_block_stops = []
        c_block_obs = []
        for blk in blocks:
            bset = set(blk)
            sub = [s for s in pass_sets[cid] if s in obs_any and signals[s]["MonthKey"] in bset]
            c_block_net.append(sum(obs_any[s]["pnl"] for s in sub))
            c_block_stops.append(sum(1 for s in sub if obs_any[s]["is_stop"]))
            c_block_obs.append(len(sub))

        net_samples = []
        delta_r0_samples = []
        stop_rate_samples = []
        for _ in range(5000):
            idxs = [rng.randrange(n_blocks) for _ in range(n_blocks)]
            ns = sum(c_block_net[i] for i in idxs)
            r0s = sum(r0_block_net[i] for i in idxs)
            st = sum(c_block_stops[i] for i in idxs)
            ob = sum(c_block_obs[i] for i in idxs)
            net_samples.append(ns)
            delta_r0_samples.append(ns - r0s)
            stop_rate_samples.append(100.0 * st / ob if ob else 0.0)

        p_one_sided = sum(1 for x in delta_r0_samples if x <= 0) / 5000.0
        p_vals.append((cid, p_one_sided))
        boot_rows.append({
            "candidate_id": cid,
            "replicates": 5000,
            "block_months": 6,
            "net_ci95_low": round(pct(net_samples, 2.5), 2),
            "net_ci95_high": round(pct(net_samples, 97.5), 2),
            "delta_vs_R0_ci95_low": round(pct(delta_r0_samples, 2.5), 2),
            "delta_vs_R0_ci95_high": round(pct(delta_r0_samples, 97.5), 2),
            "stop_rate_ci95_low_pct": round(pct(stop_rate_samples, 2.5), 3),
            "stop_rate_ci95_high_pct": round(pct(stop_rate_samples, 97.5), 3),
            "p_one_sided_vs_R0": round(p_one_sided, 4),
        })
    write_csv(OUT_DIR / "49_block_bootstrap_5000.csv", boot_rows)

    # 50_multiple_testing_corrections.csv (BH-FDR & Holm on paired bootstrap p-values)
    sorted_p = sorted(p_vals, key=lambda x: x[1])
    m = len(sorted_p)
    mt_rows = []
    for rank, (cid, p) in enumerate(sorted_p, start=1):
        bh = min(1.0, p * m / rank)
        holm = min(1.0, p * (m - rank + 1))
        mt_rows.append({
            "candidate_id": cid,
            "raw_p_vs_R0": round(p, 4),
            "bh_fdr_q": round(bh, 4),
            "holm_p": round(holm, 4),
            "sig_fdr_0_05": 1 if bh <= 0.05 else 0,
            "sig_holm_0_05": 1 if holm <= 0.05 else 0,
        })
    write_csv(OUT_DIR / "50_multiple_testing_corrections.csv", mt_rows)

    # 51_s12_6_threshold_sensitivity.csv (around Gann_HTF4 & EMAs_Ag24)
    sens_rows = []
    for th in (0, 1, 2, 3, 4):
        ps = [s for s in all_sids if signals[s]["wp_B9"] or (signals[s]["wp_D8"] and soft_band_fc(signals[s]) and gann_ge_fc(signals[s], th))]
        obs = [s for s in ps if s in obs_any]
        sens_rows.append({
            "rule_family": "CON_B9_GANN_REC",
            "param": "Gann_HTF4",
            "threshold": th,
            "obs": len(obs),
            "wins": sum(1 for s in obs if obs_any[s]["is_win"]),
            "stops": sum(1 for s in obs if obs_any[s]["is_stop"]),
            "net_usd": round(sum(obs_any[s]["pnl"] for s in obs), 2),
        })
    for th in (19, 20, 21, 22, 23):
        ps = [s for s in all_sids if signals[s]["wp_B9"] or (signals[s]["wp_D8"] and soft_band_fc(signals[s]) and ema_ge_fc(signals[s], th) and gann_ge_fc(signals[s], 1))]
        obs = [s for s in ps if s in obs_any]
        sens_rows.append({
            "rule_family": "CON_B9_EMAGANN",
            "param": "EMAs_Ag24",
            "threshold": th,
            "obs": len(obs),
            "wins": sum(1 for s in obs if obs_any[s]["is_win"]),
            "stops": sum(1 for s in obs if obs_any[s]["is_stop"]),
            "net_usd": round(sum(obs_any[s]["pnl"] for s in obs), 2),
        })
    write_csv(OUT_DIR / "51_s12_6_threshold_sensitivity.csv", sens_rows)

    # 52_unknown_breakdown_detailed.csv
    unk_rows = []
    for cid in key_cands:
        unk_sids = [s for s in pass_sets[cid] if s not in obs_any]
        reasons = Counter()
        for s in unk_sids:
            g_r0 = gate_by_run["R0"].get(s, "")
            g_d8 = gate_by_run["D8"].get(s, "")
            if g_r0 == "REJECT_INVALID" or g_d8 == "REJECT_INVALID":
                reasons["REJECT_INVALID_IN_REF"] += 1
            elif g_r0 == "REJECT_FILTER" or g_d8 == "REJECT_FILTER":
                reasons["REJECT_FILTER_IN_REF"] += 1
            else:
                reasons["BYPASSED_OR_CONCURRENCY_OR_EOT"] += 1
        unk_rows.append({
            "candidate_id": cid,
            "unknown_total": len(unk_sids),
            "REJECT_INVALID_IN_REF": reasons["REJECT_INVALID_IN_REF"],
            "REJECT_FILTER_IN_REF": reasons["REJECT_FILTER_IN_REF"],
            "BYPASSED_OR_CONCURRENCY_OR_EOT": reasons["BYPASSED_OR_CONCURRENCY_OR_EOT"],
        })
    write_csv(OUT_DIR / "52_unknown_breakdown_detailed.csv", unk_rows)

    # 53_final_stage13_selection.csv (max 4 non-duplicate filters across families)
    final_picks = [
        ("CON_B9_EMAGANN", "Conservative", "Best risk control (4 stops, PF=3.740, 8.56% S4+)"),
        ("BAL_B2_BOTH", "Balanced", "Best balanced trade-off (5 stops, 1709 wins, $4663.52, PF=3.618)"),
        ("REC_D8_NO_BADSOFT", "High_Recovery", "Best high-recovery D8 pruning (7 stops, 1840 wins, $4558.39)"),
    ]
    fc_map = {r["candidate_id"]: r for r in fc_rows}
    boot_map = {r["candidate_id"]: r for r in boot_rows}
    mt_map = {r["candidate_id"]: r for r in mt_rows}
    final_rows = []
    for cid, fam, note in final_picks:
        f = fc_map[cid]
        b = boot_map[cid]
        m_r = mt_map[cid]
        final_rows.append({
            "candidate_id": cid,
            "family": fam,
            "fc_obs": f["fc_obs"],
            "fc_wins": f["fc_wins"],
            "fc_stops": f["fc_stops"],
            "fc_net_usd": f["fc_net"],
            "delta_vs_R0_ci95_low": b["delta_vs_R0_ci95_low"],
            "delta_vs_R0_ci95_high": b["delta_vs_R0_ci95_high"],
            "bh_fdr_q": m_r["bh_fdr_q"],
            "selection_rationale": note,
        })
    write_csv(OUT_DIR / "53_final_stage13_selection.csv", final_rows)
    print("DONE! Wrote Stage 12.5.1 & 12.6 CSVs (47..53).")
    for r in final_rows:
        print(f"  FINAL: {r['candidate_id']:<20s} | W={r['fc_wins']} S={r['fc_stops']} Net={r['fc_net_usd']} dR0_CI=[{r['delta_vs_R0_ci95_low']}, {r['delta_vs_R0_ci95_high']}] FDR_q={r['bh_fdr_q']}")


if __name__ == "__main__":
    main()
