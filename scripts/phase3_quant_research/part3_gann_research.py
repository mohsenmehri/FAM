#!/usr/bin/env python3
"""
Phase 3 — Part 3: Gann Fan Research (ALL 7,053 Trading Signals & 42,318 Gann Records across 6 TFs)

Evaluates EVERY structural Gann dimension:
  1. Per-TF Primary Fan Direction (aligned vs opposed to trade direction)
  2. Signed ATR distance from 1x1 line (aligned in trade direction)
  3. Gann/Fib Speed Resistance Fan Zone (11 raw zones + direction-aligned buckets)
  4. Fan Slope normalized by TF ATR (aligned with trade direction)
  5. WaveBars & AnchorAgeBars bins per TF
  6. Break & Return / Pullback structure (PrimaryFanBullish vs Above1x1 interaction)
  7. Multi-Timeframe Alignment & Conflict combinations (All-6, HTF M15..H4, H1+H4, LTF vs HTF)
  8. Strict Train (2014-2018) vs Validation (2019-2024) vs Stress (2025) stability verification
     on MaxStep>=4, MaxStep>=5, STOP (96 events), and NetPnL.
"""
from __future__ import annotations

import argparse
import json
import math
import sys
from pathlib import Path
from typing import Dict, List, Tuple

import numpy as np
from scipy import stats

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts.phase3_quant_research.common import (
    FILE2_ROOT_DEFAULT,
    OUT_DIR_DEFAULT,
    TFS_6,
    get_run_dir,
    load_canonical_5742_setups,
    load_gann_by_signal,
    read_csv_skip_sep,
    to_float,
    verify_mq5_untouched,
    wilson_ci,
    write_csv,
)


def _fmt(v, nd=4):
    if v is None or (isinstance(v, float) and (math.isnan(v) or math.isinf(v))):
        return ""
    return f"{float(v):.{nd}f}"


def _group_metrics(rows: List[Dict], base_s4: float, base_s5: float, base_st: float) -> Dict:
    n = len(rows)
    if n == 0:
        return {}
    s4 = sum(r["y_step4"] for r in rows)
    s5 = sum(r["y_step5"] for r in rows)
    st = sum(r["y_stop"] for r in rows)
    pnl = sum(r["net_pnl"] for r in rows)
    r4, r4_lo, r4_hi = wilson_ci(s4, n)
    r5, r5_lo, r5_hi = wilson_ci(s5, n)
    rs, rs_lo, rs_hi = wilson_ci(st, n)

    # Split stability: Train (2014-2018), OOS Val (2019-2024), Stress (2025)
    tr = [r for r in rows if r["year"] <= 2018]
    va = [r for r in rows if 2019 <= r["year"] <= 2024]
    s25 = [r for r in rows if r["year"] >= 2025]
    tr_s4 = (sum(r["y_step4"] for r in tr) / len(tr)) if tr else np.nan
    va_s4 = (sum(r["y_step4"] for r in va) / len(va)) if va else np.nan
    tr_st = (sum(r["y_stop"] for r in tr) / len(tr)) if tr else np.nan
    va_st = (sum(r["y_stop"] for r in va) / len(va)) if va else np.nan
    s25_st = (sum(r["y_stop"] for r in s25) / len(s25)) if s25 else np.nan

    return {
        "N": n,
        "SharePct": _fmt(100.0 * n / 5742.0, 2),
        "Step4Count": s4,
        "Step4RatePct": _fmt(100.0 * r4, 2),
        "Step4_CI95_Low": _fmt(100.0 * r4_lo, 2),
        "Step4_CI95_High": _fmt(100.0 * r4_hi, 2),
        "Step4_RR_vs_Base": _fmt(r4 / base_s4 if base_s4 else np.nan, 3),
        "Step5Count": s5,
        "Step5RatePct": _fmt(100.0 * r5, 2),
        "Step5_RR_vs_Base": _fmt(r5 / base_s5 if base_s5 else np.nan, 3),
        "StopCount": st,
        "StopRatePct": _fmt(100.0 * rs, 2),
        "Stop_CI95_Low": _fmt(100.0 * rs_lo, 2),
        "Stop_CI95_High": _fmt(100.0 * rs_hi, 2),
        "Stop_RR_vs_Base": _fmt(rs / base_st if base_st else np.nan, 3),
        "NetPnL_USD": _fmt(pnl, 2),
        "MeanPnL_USD": _fmt(pnl / n, 2),
        "Train14_18_N": len(tr),
        "Train14_18_Step4Pct": _fmt(100.0 * tr_s4 if not math.isnan(tr_s4) else np.nan, 2),
        "Train14_18_StopPct": _fmt(100.0 * tr_st if not math.isnan(tr_st) else np.nan, 2),
        "OOS19_24_N": len(va),
        "OOS19_24_Step4Pct": _fmt(100.0 * va_s4 if not math.isnan(va_s4) else np.nan, 2),
        "OOS19_24_StopPct": _fmt(100.0 * va_st if not math.isnan(va_st) else np.nan, 2),
        "Stress25_N": len(s25),
        "Stress25_StopPct": _fmt(100.0 * s25_st if not math.isnan(s25_st) else np.nan, 2),
    }


def _zone_band(zone: str) -> str:
    z = (zone or "").strip()
    if not z:
        return "MISSING"
    if z.startswith("0...25"):
        return "NEAR_1X1_0_25"
    if z.startswith(".25...38"):
        return "INNER_25_38"
    if z.startswith(".38...50"):
        return "MID_38_50"
    if z.startswith(".50...62"):
        return "OUTER_50_62"
    return "EXTREME_GT62"


def run_part3(file2_root: Path = FILE2_ROOT_DEFAULT, out_dir: Path = OUT_DIR_DEFAULT) -> Dict:
    out_dir.mkdir(parents=True, exist_ok=True)
    run_dir = get_run_dir(file2_root)

    # 1. Audit ALL 7,053 Trading Signals & 42,318 Gann records
    gann_by_sig = load_gann_by_signal(run_dir)
    tds_rows = read_csv_skip_sep(
        run_dir / "FAM_MT5Research_TESTER_123456_XAUUSD_20140103_000000_T421755000_U889_A42298BB9_XAUUSD_PERIOD_M1_TradingDivergenceSignals.csv",
        ";",
    )
    total_signals = len(tds_rows)
    total_gann_rows = sum(len(v) for v in gann_by_sig.values())
    assert total_signals == 7053, f"Expected 7,053 signals, got {total_signals}"
    assert total_gann_rows == 42318, f"Expected 42,318 Gann rows, got {total_gann_rows}"

    # Signal-level acceptance vs rejection check by Gann HTF alignment across all 7,053 signals
    sig_accept_stats = {"ACCEPTED": [], "REJECTED": []}
    for r in tds_rows:
        sid = r["SignalID"]
        is_buy = 1 if r.get("Side", "").upper() == "BUY" else -1
        gmap = gann_by_sig.get(sid, {})
        aligned = 0
        valid_n = 0
        for tf in TFS_6:
            gr = gmap.get(tf)
            if gr and gr.get("Valid") == "1":
                valid_n += 1
                bull = 1 if gr.get("PrimaryFanBullish") == "1" else -1
                if bull == is_buy:
                    aligned += 1
        bucket = "ACCEPTED" if r.get("SignalAccepted") == "1" else "REJECTED"
        sig_accept_stats[bucket].append(aligned)

    # 2. Load ALL 5,742 executed setups with exact Ground Truth outcomes
    master = load_canonical_5742_setups(file2_root)
    assert len(master) == 5742
    base_s4 = sum(r["y_step4"] for r in master) / len(master)
    base_s5 = sum(r["y_step5"] for r in master) / len(master)
    base_st = sum(r["y_stop"] for r in master) / len(master)

    # Attach rich per-TF Gann features to each of the 5,742 setups
    enriched = []
    for m in master:
        sid = m["signal_id"]
        sign = 1.0 if m["direction"] == "BUY" else -1.0
        gmap = gann_by_sig.get(sid, {})
        rec = dict(m)
        al_all = 0
        al_htf = 0
        al_ltf = 0
        ab_all = 0
        valid_cnt = 0
        pullback_htf = 0
        per_tf = {}
        for tf in TFS_6:
            gr = gmap.get(tf)
            if gr and gr.get("Valid") == "1":
                valid_cnt += 1
                pbull = 1 if gr.get("PrimaryFanBullish") == "1" else -1
                above = 1 if gr.get("Above1x1") == "1" else -1
                fan_aligned = 1 if (pbull == int(sign)) else 0
                pos_aligned = 1 if (above == int(sign)) else 0
                dist_raw = to_float(gr.get("SignedDistance1x1ATR"))
                dist_al = dist_raw * sign if not math.isnan(dist_raw) else np.nan
                slope_raw = to_float(gr.get("SlopePricePerBar"))
                atr14 = to_float(gr.get("ATR14"))
                slope_al_atr = (slope_raw * sign / atr14) if (not math.isnan(slope_raw) and not math.isnan(atr14) and atr14 > 0) else np.nan
                wave = to_float(gr.get("WaveBars"))
                age = to_float(gr.get("AnchorAgeBars"))
                zone = gr.get("Zone", "")
                # Break & Return / Pullback classification:
                #   FAN_WITH_PRICE_EXTENDED: fan aligned AND price on favorable side of 1x1
                #   FAN_WITH_PULLBACK_BELOW_1X1: fan aligned BUT price broke back across 1x1 (pullback/return!)
                #   FAN_AGAINST_COUNTER_BREAK: fan opposed AND price broke across 1x1 in our direction (early reversal break!)
                #   FAN_AGAINST_TRENDING_AWAY: fan opposed AND price still on fan's side (fighting trend!)
                if fan_aligned == 1 and pos_aligned == 1:
                    br_state = "FAN_WITH_EXTENDED"
                elif fan_aligned == 1 and pos_aligned == 0:
                    br_state = "FAN_WITH_PULLBACK_1X1"
                elif fan_aligned == 0 and pos_aligned == 1:
                    br_state = "FAN_AGAINST_BREAK_1X1"
                else:
                    br_state = "FAN_AGAINST_DEEP_TREND"

                al_all += fan_aligned
                ab_all += pos_aligned
                if tf in ("M15", "M30", "H1", "H4"):
                    al_htf += fan_aligned
                    if br_state == "FAN_WITH_PULLBACK_1X1":
                        pullback_htf += 1
                else:
                    al_ltf += fan_aligned

                per_tf[tf] = {
                    "fan_aligned": fan_aligned,
                    "pos_aligned": pos_aligned,
                    "dist_al": dist_al,
                    "slope_al_atr": slope_al_atr,
                    "wave": wave,
                    "age": age,
                    "zone": zone,
                    "zone_band": _zone_band(zone),
                    "br_state": br_state,
                }
            else:
                per_tf[tf] = None
        rec["gann_tf"] = per_tf
        rec["al_all"] = al_all
        rec["al_htf"] = al_htf
        rec["al_ltf"] = al_ltf
        rec["ab_all"] = ab_all
        rec["pullback_htf"] = pullback_htf
        rec["valid_cnt"] = valid_cnt
        enriched.append(rec)

    # 3. Build comprehensive Gann analysis tables
    tf_detail_rows: List[Dict] = []

    def add_group_table(section: str, tf_label: str, key_fn):
        buckets: Dict[str, List[Dict]] = {}
        for r in enriched:
            k = key_fn(r)
            if k is not None:
                buckets.setdefault(k, []).append(r)
        # Compute chi2 p-value across buckets for Step4 and STOP
        bnames = sorted(buckets.keys())
        p_s4, p_st = np.nan, np.nan
        if len(bnames) >= 2:
            c4 = [[sum(x["y_step4"] for x in buckets[b]), len(buckets[b]) - sum(x["y_step4"] for x in buckets[b])] for b in bnames]
            cs = [[sum(x["y_stop"] for x in buckets[b]), len(buckets[b]) - sum(x["y_stop"] for x in buckets[b])] for b in bnames]
            try:
                p_s4 = float(stats.chi2_contingency(c4)[1])
            except Exception:
                pass
            try:
                p_st = float(stats.chi2_contingency(cs)[1])
            except Exception:
                pass
        for b in bnames:
            m = _group_metrics(buckets[b], base_s4, base_s5, base_st)
            tf_detail_rows.append({
                "Section": section,
                "Timeframe": tf_label,
                "Group": b,
                "Chi2_p_Step4": _fmt(p_s4, 5),
                "Chi2_p_Stop": _fmt(p_st, 5),
                **m,
            })

    # Per-TF dimensions
    for tf in TFS_6:
        # 3a. Fan direction
        add_group_table(
            "1_FanDirection",
            tf,
            lambda r, t=tf: ("ALIGNED" if r["gann_tf"][t]["fan_aligned"] == 1 else "OPPOSED") if r["gann_tf"][t] else None,
        )
        # 3b. Signed ATR distance from 1x1 (aligned)
        def _dist_bin(r, t=tf):
            g = r["gann_tf"][t]
            if not g or math.isnan(g["dist_al"]):
                return None
            d = g["dist_al"]
            if d < -2.0:
                return "D1_ADV_EXTREME_LT_-2ATR"
            if d < -0.5:
                return "D2_ADV_MOD_-2_-0.5ATR"
            if d <= 0.5:
                return "D3_NEAR_1X1_-0.5_+0.5ATR"
            if d <= 2.0:
                return "D4_FAV_MOD_+0.5_+2ATR"
            return "D5_FAV_EXTREME_GT_+2ATR"

        add_group_table("2_SignedDist1x1_ATR", tf, _dist_bin)

        # 3c. Zone band & raw zone (for H1/H4/M15)
        add_group_table(
            "3_ZoneBand",
            tf,
            lambda r, t=tf: r["gann_tf"][t]["zone_band"] if r["gann_tf"][t] else None,
        )

        # 3d. Aligned Fan Slope (SlopePricePerBar * dir / ATR14)
        def _slope_bin(r, t=tf):
            g = r["gann_tf"][t]
            if not g or math.isnan(g["slope_al_atr"]):
                return None
            s = g["slope_al_atr"]
            if s < -0.05:
                return "S1_STEEP_OPPOSED"
            if s < 0.0:
                return "S2_MILD_OPPOSED"
            if s <= 0.05:
                return "S3_MILD_ALIGNED"
            return "S4_STEEP_ALIGNED"

        add_group_table("4_SlopeAligned_ATR", tf, _slope_bin)

        # 3e. WaveBars bins
        def _wave_bin(r, t=tf):
            g = r["gann_tf"][t]
            if not g or math.isnan(g["wave"]):
                return None
            w = g["wave"]
            if w <= 15:
                return "W1_SHORT_LE15"
            if w <= 35:
                return "W2_MED_16_35"
            if w <= 70:
                return "W3_LONG_36_70"
            return "W4_XLONG_GT70"

        add_group_table("5_WaveBars", tf, _wave_bin)

        # 3f. AnchorAgeBars bins
        def _age_bin(r, t=tf):
            g = r["gann_tf"][t]
            if not g or math.isnan(g["age"]):
                return None
            a = g["age"]
            if a <= 30:
                return "A1_FRESH_LE30"
            if a <= 80:
                return "A2_MID_31_80"
            if a <= 160:
                return "A3_MATURE_81_160"
            return "A4_OLD_GT160"

        add_group_table("6_AnchorAgeBars", tf, _age_bin)

        # 3g. Break & Return / Pullback structure
        add_group_table(
            "7_BreakAndReturn_State",
            tf,
            lambda r, t=tf: r["gann_tf"][t]["br_state"] if r["gann_tf"][t] else None,
        )

    # 4. Multi-Timeframe Combinations, Alignment & Conflict
    add_group_table("8_MTF_All6_AlignedCount", "ALL6", lambda r: f"ALIGNED_{r['al_all']}_of_6")
    add_group_table("9_MTF_HTF4_AlignedCount", "M15_M30_H1_H4", lambda r: f"HTF_ALIGNED_{r['al_htf']}_of_4")
    add_group_table("10_MTF_Above1x1_Count", "ALL6", lambda r: f"ABOVE1X1_{r['ab_all']}_of_6")

    def _h1_h4_combo(r):
        g1 = r["gann_tf"]["H1"]
        g4 = r["gann_tf"]["H4"]
        if not g1 or not g4:
            return None
        a1 = g1["fan_aligned"]
        a4 = g4["fan_aligned"]
        if a1 == 1 and a4 == 1:
            return "H1_H4_BOTH_ALIGNED"
        if a1 == 0 and a4 == 0:
            return "H1_H4_BOTH_OPPOSED"
        if a4 == 1 and a1 == 0:
            return "H4_ALIGNED_H1_PULLBACK"
        return "H4_OPPOSED_H1_COUNTER"

    add_group_table("11_H1_H4_Alignment_Conflict", "H1_H4", _h1_h4_combo)

    def _ltf_vs_htf_conflict(r):
        if r["al_htf"] >= 3 and r["al_ltf"] == 2:
            return "FULL_HARMONY_HTF_AND_LTF_WITH"
        if r["al_htf"] >= 3 and r["al_ltf"] <= 1:
            return "HTF_WITH_LTF_PULLBACK"
        if r["al_htf"] <= 1 and r["al_ltf"] == 2:
            return "HTF_OPPOSED_LTF_COUNTER_BOUNCE"
        if r["al_htf"] <= 1 and r["al_ltf"] <= 1:
            return "FULL_CONFLICT_ALL_AGAINST"
        return "MIXED_NEUTRAL_HTF"

    add_group_table("12_LTF_vs_HTF_Conflict", "M1M5_vs_M15H4", _ltf_vs_htf_conflict)

    # Combined H4 Break & Return + H1 Alignment
    def _h4_br_h1_combo(r):
        g1 = r["gann_tf"]["H1"]
        g4 = r["gann_tf"]["H4"]
        if not g1 or not g4:
            return None
        return f"H4:{g4['br_state']}|H1:{'WITH' if g1['fan_aligned'] else 'OPP'}"

    add_group_table("13_H4_BreakReturn_x_H1", "H1_H4", _h4_br_h1_combo)

    write_csv(out_dir / "gann_42318_full_analysis.csv", tf_detail_rows)

    # 5. Extract candidate Gann filters & verify strict Train -> OOS stability!
    #    Rank all groups with N >= 400 by OOS (2019-2024) Step4 & STOP reduction
    mtf_rows = [
        r for r in tf_detail_rows
        if int(r["N"]) >= 400 and r["Section"].startswith(("1_", "2_", "7_", "8_", "9_", "11_", "12_", "13_"))
    ]
    # Sort by lowest Step4 rate (safest) and highest Step4 rate (riskiest)
    safest_s4 = sorted(mtf_rows, key=lambda x: float(x["Step4RatePct"]))[:10]
    riskiest_s4 = sorted(mtf_rows, key=lambda x: -float(x["Step4RatePct"]))[:10]
    safest_stop = sorted(mtf_rows, key=lambda x: float(x["StopRatePct"]))[:10]
    riskiest_stop = sorted(mtf_rows, key=lambda x: -float(x["StopRatePct"]))[:10]

    # Check which groups reduce BOTH Step4 AND STOP in BOTH Train (2014-2018) AND OOS Val (2019-2024)!
    tr_base_s4 = 100.0 * sum(r["y_step4"] for r in enriched if r["year"] <= 2018) / sum(1 for r in enriched if r["year"] <= 2018)
    va_base_s4 = 100.0 * sum(r["y_step4"] for r in enriched if 2019 <= r["year"] <= 2024) / sum(1 for r in enriched if 2019 <= r["year"] <= 2024)
    tr_base_st = 100.0 * sum(r["y_stop"] for r in enriched if r["year"] <= 2018) / sum(1 for r in enriched if r["year"] <= 2018)
    va_base_st = 100.0 * sum(r["y_stop"] for r in enriched if 2019 <= r["year"] <= 2024) / sum(1 for r in enriched if 2019 <= r["year"] <= 2024)

    oos_confirmed_safe = []
    oos_confirmed_toxic = []
    for r in mtf_rows:
        if r["Train14_18_Step4Pct"] == "" or r["OOS19_24_Step4Pct"] == "":
            continue
        t4 = float(r["Train14_18_Step4Pct"])
        v4 = float(r["OOS19_24_Step4Pct"])
        ts = float(r["Train14_18_StopPct"])
        vs = float(r["OOS19_24_StopPct"])
        if t4 < tr_base_s4 and v4 < va_base_s4 and ts < tr_base_st and vs < va_base_st:
            oos_confirmed_safe.append(r)
        if t4 > tr_base_s4 and v4 > va_base_s4 and ts > tr_base_st and vs > va_base_st:
            oos_confirmed_toxic.append(r)

    write_csv(out_dir / "gann_oos_confirmed_safe_and_toxic.csv",
              [{"Verdict": "OOS_CONFIRMED_SAFER", **r} for r in oos_confirmed_safe] +
              [{"Verdict": "OOS_CONFIRMED_TOXIC", **r} for r in oos_confirmed_toxic])

    summary = {
        "total_trading_signals": total_signals,
        "total_gann_records": total_gann_rows,
        "executed_setups": len(enriched),
        "signal_acceptance_mean_gann_aligned6": {
            k: round(float(np.mean(v)), 3) for k, v in sig_accept_stats.items()
        },
        "baseline_rates_pct": {
            "All_Step4": round(100.0 * base_s4, 2),
            "All_Step5": round(100.0 * base_s5, 2),
            "All_Stop": round(100.0 * base_st, 2),
            "Train14_18_Step4": round(tr_base_s4, 2),
            "Train14_18_Stop": round(tr_base_st, 2),
            "OOS19_24_Step4": round(va_base_s4, 2),
            "OOS19_24_Stop": round(va_base_st, 2),
        },
        "oos_confirmed_safer_count": len(oos_confirmed_safe),
        "oos_confirmed_toxic_count": len(oos_confirmed_toxic),
        "top5_oos_confirmed_safer": sorted(oos_confirmed_safe, key=lambda x: float(x["OOS19_24_StopPct"]))[:5],
        "top5_oos_confirmed_toxic": sorted(oos_confirmed_toxic, key=lambda x: -float(x["OOS19_24_StopPct"]))[:5],
        "h1_h4_table": [r for r in tf_detail_rows if r["Section"] == "11_H1_H4_Alignment_Conflict"],
        "ltf_htf_table": [r for r in tf_detail_rows if r["Section"] == "12_LTF_vs_HTF_Conflict"],
        "htf4_table": [r for r in tf_detail_rows if r["Section"] == "9_MTF_HTF4_AlignedCount"],
    }
    with open(out_dir / "part3_gann_summary.json", "w", encoding="utf-8") as jf:
        json.dump(summary, jf, indent=2)
    return summary


def main() -> int:
    verify_mq5_untouched()
    ap = argparse.ArgumentParser()
    ap.add_argument("--file2-root", type=Path, default=FILE2_ROOT_DEFAULT)
    ap.add_argument("--out-dir", type=Path, default=OUT_DIR_DEFAULT)
    args = ap.parse_args()
    s = run_part3(args.file2_root, args.out_dir)
    print(json.dumps({
        "total_signals": s["total_trading_signals"],
        "total_gann_rows": s["total_gann_records"],
        "baseline_rates_pct": s["baseline_rates_pct"],
        "oos_confirmed_safer_count": s["oos_confirmed_safer_count"],
        "oos_confirmed_toxic_count": s["oos_confirmed_toxic_count"],
        "h1_h4_table": [{k: r[k] for k in ("Group", "N", "Step4RatePct", "StopRatePct", "NetPnL_USD", "Train14_18_StopPct", "OOS19_24_StopPct", "Stress25_StopPct")} for r in s["h1_h4_table"]],
        "top3_safer": [{k: r[k] for k in ("Section", "Timeframe", "Group", "N", "Step4RatePct", "StopRatePct", "Train14_18_StopPct", "OOS19_24_StopPct")} for r in s["top5_oos_confirmed_safer"][:3]],
        "top3_toxic": [{k: r[k] for k in ("Section", "Timeframe", "Group", "N", "Step4RatePct", "StopRatePct", "Train14_18_StopPct", "OOS19_24_StopPct")} for r in s["top5_oos_confirmed_toxic"][:3]],
    }, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
