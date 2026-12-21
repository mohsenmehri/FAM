"""Single-pass streaming aggregators for all 18 FAM 2.3.3 datasets (especially DS-02 & DS-04).

Memory-bounded streaming:
- DS-02 (1,091,196 rows, 688 MB): single-pass fast split + float32 arrays for exact medians.
- DS-04 (1,094,250 rows, 4.27 GB): single-pass fast split + float32 arrays (~130 MB peak) for exact
  medians/quantiles across all 8 horizons, plus Year/Session/Scale/Direction/RecordSource matrices.
- Summarizes DS-05c, DS-05d, DS-05e, DS-06, DS-06b, DS-06c, DS-06d, DS-06e, DS-06f, DS-07, DS-08, DS-09.
"""
from __future__ import annotations

import array
import csv
import json
import math
import time
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

from v2_common import (
    ME_HORIZONS,
    PIVOT_SCALES,
    describe_values,
    find_dataset_file,
    iter_csv_dicts,
    percentile_sorted,
    safe_float,
    safe_int,
    to_cents,
    cents_to_float,
)


def _array_quantiles(arr: array.array, places: int = 4) -> dict[str, Any]:
    n = len(arr)
    if n == 0:
        return {"n": 0, "mean": None, "q25": None, "median": None, "q75": None, "p90": None}
    s = sorted(arr)
    mean_v = sum(s) / n
    return {
        "n": n,
        "mean": round(mean_v, places),
        "q25": round(percentile_sorted(s, 0.25), places),
        "median": round(percentile_sorted(s, 0.50), places),
        "q75": round(percentile_sorted(s, 0.75), places),
        "p90": round(percentile_sorted(s, 0.90), places),
    }


def _session_from_hour(hour: int) -> str:
    if 0 <= hour < 7:
        return "ASIA"
    if 7 <= hour < 12:
        return "LONDON"
    if 12 <= hour < 16:
        return "OVERLAP"
    return "NEWYORK"


def stream_ds02(run_dir: Path) -> dict[str, Any]:
    """Stream all 1,091,196 rows of DS-02 (DivergenceCandidates.csv)."""
    t0 = time.monotonic()
    p = find_dataset_file(run_dir, "*DivergenceCandidates.csv")

    total = 0
    by_scale: dict[str, dict[str, Any]] = {}
    by_pattern: dict[str, dict[str, Any]] = {}
    by_side: dict[str, dict[str, Any]] = {}
    by_combo: dict[tuple[str, str, str], dict[str, Any]] = {}
    by_year: dict[str, dict[str, Any]] = {}
    by_session: dict[str, dict[str, Any]] = {}

    def _new_acc() -> dict[str, Any]:
        return {
            "n": 0,
            "line_clear": 0,
            "legacy_pass": 0,
            "zone_pass": 0,
            "q_sum": 0.0,
            "p_atr_sum": 0.0,
            "rsi_sp_sum": 0.0,
            "prom_sum": 0.0,
            "sym_sum": 0.0,
            "span_sum": 0.0,
        }

    def _upd(acc: dict[str, Any], lc: bool, lp: bool, zp: bool, q: float, pa: float, rs: float, pr: float, sy: float, sp: float) -> None:
        acc["n"] += 1
        if lc:
            acc["line_clear"] += 1
        if lp:
            acc["legacy_pass"] += 1
        if zp:
            acc["zone_pass"] += 1
        acc["q_sum"] += q
        acc["p_atr_sum"] += pa
        acc["rsi_sp_sum"] += rs
        acc["prom_sum"] += pr
        acc["sym_sum"] += sy
        acc["span_sum"] += sp

    q_arr = array.array("f")
    pa_arr = array.array("f")
    rs_arr = array.array("f")
    pr_arr = array.array("f")
    sy_arr = array.array("f")
    sp_arr = array.array("f")

    with p.open("r", encoding="utf-8-sig", newline="") as fh:
        first = fh.readline()
        if not first.startswith("sep="):
            fh.seek(0)
        hdr = fh.readline().rstrip("\r\n").split(";")
        ncols = len(hdr)
        idx = {c: i for i, c in enumerate(hdr)}
        i_conf = idx["ConfirmationTime"]
        i_side = idx["Side"]
        i_pat = idx["PatternType"]
        i_scale = idx["PivotScale"]
        i_span = idx["Span"]
        i_patr = idx["PriceSpreadATR14"]
        i_rsisp = idx["RSISpread"]
        i_prom = idx["MinPromATR14"]
        i_sym = idx["GapSymmetry"]
        i_lc = idx["LineClearPass"]
        i_lp = idx["LegacyFiltersPass"]
        i_zp = idx["LegacyZonePass"]
        i_q = idx["QualityScore"]

        for line in fh:
            if not line.strip():
                continue
            parts = line.rstrip("\r\n").split(";")
            if len(parts) != ncols:
                parts = next(csv.reader([line], delimiter=";"))
            total += 1
            conf = parts[i_conf]
            year = conf[:4]
            hr = int(conf[11:13]) if len(conf) >= 13 else 0
            sess = _session_from_hour(hr)
            side = parts[i_side]
            pat = parts[i_pat]
            scale = parts[i_scale]
            lc = parts[i_lc] == "1"
            lp = parts[i_lp] == "1"
            zp = parts[i_zp] == "1"
            q = float(parts[i_q]) if parts[i_q] else 0.0
            pa = float(parts[i_patr]) if parts[i_patr] else 0.0
            rs = float(parts[i_rsisp]) if parts[i_rsisp] else 0.0
            pr = float(parts[i_prom]) if parts[i_prom] else 0.0
            sy = float(parts[i_sym]) if parts[i_sym] else 0.0
            sp = float(parts[i_span]) if parts[i_span] else 0.0

            q_arr.append(q)
            pa_arr.append(pa)
            rs_arr.append(rs)
            pr_arr.append(pr)
            sy_arr.append(sy)
            sp_arr.append(sp)

            for bucket, key in (
                (by_scale, scale),
                (by_pattern, pat),
                (by_side, side),
                (by_combo, (scale, pat, side)),
                (by_year, year),
                (by_session, sess),
            ):
                acc = bucket.get(key)
                if acc is None:
                    acc = _new_acc()
                    bucket[key] = acc
                _upd(acc, lc, lp, zp, q, pa, rs, pr, sy, sp)

    def _finalize(acc: dict[str, Any]) -> dict[str, Any]:
        n = acc["n"]
        return {
            "n": n,
            "share": round(n / total, 6) if total else 0.0,
            "line_clear_rate": round(acc["line_clear"] / n, 6) if n else 0.0,
            "legacy_pass_rate": round(acc["legacy_pass"] / n, 6) if n else 0.0,
            "zone_pass_rate": round(acc["zone_pass"] / n, 6) if n else 0.0,
            "quality_mean": round(acc["q_sum"] / n, 4) if n else 0.0,
            "price_spread_atr14_mean": round(acc["p_atr_sum"] / n, 4) if n else 0.0,
            "rsi_spread_mean": round(acc["rsi_sp_sum"] / n, 4) if n else 0.0,
            "min_prom_atr14_mean": round(acc["prom_sum"] / n, 4) if n else 0.0,
            "gap_symmetry_mean": round(acc["sym_sum"] / n, 4) if n else 0.0,
            "span_mean": round(acc["span_sum"] / n, 4) if n else 0.0,
        }

    return {
        "total_rows": total,
        "elapsed_sec": round(time.monotonic() - t0, 2),
        "global_distributions": {
            "QualityScore": _array_quantiles(q_arr, 4),
            "PriceSpreadATR14": _array_quantiles(pa_arr, 4),
            "RSISpread": _array_quantiles(rs_arr, 4),
            "MinPromATR14": _array_quantiles(pr_arr, 4),
            "GapSymmetry": _array_quantiles(sy_arr, 4),
            "Span": _array_quantiles(sp_arr, 2),
        },
        "by_scale": {k: _finalize(by_scale[k]) for k in PIVOT_SCALES if k in by_scale},
        "by_pattern": {k: _finalize(by_pattern[k]) for k in ("REGULAR", "HIDDEN") if k in by_pattern},
        "by_side": {k: _finalize(by_side[k]) for k in ("BUY", "SELL") if k in by_side},
        "by_combo": [
            {"scale": sc, "pattern": pt, "side": sd, **_finalize(by_combo[(sc, pt, sd)])}
            for sc in PIVOT_SCALES
            for pt in ("REGULAR", "HIDDEN")
            for sd in ("BUY", "SELL")
            if (sc, pt, sd) in by_combo
        ],
        "by_year": {k: _finalize(v) for k, v in sorted(by_year.items())},
        "by_session": {k: _finalize(by_session[k]) for k in ("ASIA", "LONDON", "OVERLAP", "NEWYORK") if k in by_session},
    }


def stream_ds04(run_dir: Path) -> dict[str, Any]:
    """Stream all 1,094,250 rows of DS-04 (MarketEdge, 4.27 GB) across all 8 horizons."""
    t0 = time.monotonic()
    p = find_dataset_file(run_dir, "MarketEdge_*.csv")

    total = 0
    censor_reasons: Counter[str] = Counter()
    max_horizon_complete_cnt: Counter[str] = Counter()
    bars_to_target_hist: Counter[int] = Counter()
    horizon_complete_cnt = 0
    is_censored_cnt = 0
    target_hit_cnt = 0
    was_exec_cnt = 0
    fut_mfe_arr = array.array("f")
    fut_mae_arr = array.array("f")
    fut_mfe_atr_arr = array.array("f")
    fut_mae_atr_arr = array.array("f")
    btt_arr = array.array("f")

    # Per-horizon accumulators
    h_stats: dict[str, dict[str, Any]] = {}
    h_arrays: dict[str, dict[str, array.array]] = {}
    for h in ME_HORIZONS:
        h_stats[h] = {
            "complete": 0,
            "incomplete": 0,
            "gap_contam": 0,
            "fav_first": 0,
            "adv_first": 0,
            "same_bar_both": 0,
            "none": 0,
            "empty_touch": 0,
            "mfe_sum": 0.0,
            "mae_sum": 0.0,
            "mfe_atr_sum": 0.0,
            "mae_atr_sum": 0.0,
            "ret_sum": 0.0,
            "tt_mfe_sum": 0.0,
            "tt_mae_sum": 0.0,
            "tt_mfe_n": 0,
            "tt_mae_n": 0,
            "ret_pos": 0,
        }
        h_arrays[h] = {
            "mfe": array.array("f"),
            "mae": array.array("f"),
            "mfe_atr": array.array("f"),
            "mae_atr": array.array("f"),
            "tt_mfe": array.array("f"),
            "tt_mae": array.array("f"),
        }

    # Grouped summaries (Year, Session, RecordSource, Scale×Direction, RecordSource×Scale)
    def _new_grp() -> dict[str, Any]:
        return {
            "n": 0,
            "exec": 0,
            "censored": 0,
            "target_hit": 0,
            "hc": 0,
            "fut_mfe_atr_sum": 0.0,
            "fut_mae_atr_sum": 0.0,
            "c15": 0,
            "mfe15_sum": 0.0,
            "mae15_sum": 0.0,
            "fav15": 0,
            "adv15": 0,
            "c60": 0,
            "mfe60_sum": 0.0,
            "mae60_sum": 0.0,
            "fav60": 0,
            "adv60": 0,
            "amb60": 0,
            "c240": 0,
            "mfe240_sum": 0.0,
            "mae240_sum": 0.0,
            "fav240": 0,
            "adv240": 0,
            "amb240": 0,
            "strat_done": 0,
            "strat_s4p": 0,
            "strat_pnl_cents": 0,
        }

    by_year: dict[str, dict[str, Any]] = {}
    by_session: dict[str, dict[str, Any]] = {}
    by_source: dict[str, dict[str, Any]] = {}
    by_scale_dir: dict[tuple[str, str], dict[str, Any]] = {}
    by_indep_scale_dir: dict[tuple[str, str], dict[str, Any]] = {}
    by_indep_match: Counter[str] = Counter()

    with p.open("r", encoding="utf-8-sig", newline="") as fh:
        first = fh.readline()
        if not first.startswith("sep="):
            fh.seek(0)
        hdr = fh.readline().rstrip("\r\n").split(",")
        ncols = len(hdr)
        idx = {c: i for i, c in enumerate(hdr)}

        i_t0 = idx["T0BarTime"]
        i_sess = idx["T0Session"]
        i_dir = idx["Direction"]
        i_scale = idx["PivotScale"]
        i_src = idx["RecordSource"]
        i_match = idx["MatchType"]
        i_exec = idx["WasExecuted"]
        i_hc = idx["HorizonComplete"]
        i_fmfe = idx["FutureMFE"]
        i_fmae = idx["FutureMAE"]
        i_fmfea = idx["FutureMFE_ATR"]
        i_fmaea = idx["FutureMAE_ATR"]
        i_thit = idx["TargetHit"]
        i_btt = idx["BarsToTarget"]
        i_cens = idx["IsCensored"]
        i_crea = idx["CensorReason"]
        i_mhc = idx["MaxHorizonComplete"]
        i_scomp = idx["StrategyOutcomeComplete"]
        i_ss4p = idx["StrategyStep4Plus"]
        i_spnl = idx["StrategyFinalPnL"]

        h_idx = {}
        for h in ME_HORIZONS:
            h_idx[h] = (
                idx[f"MFE_{h}"],
                idx[f"MAE_{h}"],
                idx[f"MFE_ATR_{h}"],
                idx[f"MAE_ATR_{h}"],
                idx[f"TimeToMFE_{h}"],
                idx[f"TimeToMAE_{h}"],
                idx[f"TouchOrder_1ATR_{h}"],
                idx[f"Return_{h}"],
                idx[f"Complete_{h}"],
                idx[f"GapContaminated_{h}"],
            )

        for line in fh:
            if not line.strip():
                continue
            parts = line.rstrip("\r\n").split(",")
            if len(parts) != ncols:
                parts = next(csv.reader([line], delimiter=","))
            total += 1

            yr = parts[i_t0][:4]
            sess = parts[i_sess] or "UNKNOWN"
            direc = parts[i_dir]
            scale = parts[i_scale] or "UNKNOWN"
            src = parts[i_src]
            is_exec = parts[i_exec] == "1"
            is_hc = parts[i_hc] == "1"
            is_cens = parts[i_cens] == "1"
            crea = parts[i_crea] or "NONE"
            thit = parts[i_thit] == "1"

            if is_exec:
                was_exec_cnt += 1
            if is_hc:
                horizon_complete_cnt += 1
            if is_cens:
                is_censored_cnt += 1
            censor_reasons[crea] += 1
            max_horizon_complete_cnt[parts[i_mhc] or "0"] += 1

            fmfe_v = float(parts[i_fmfe]) if parts[i_fmfe] else 0.0
            fmae_v = float(parts[i_fmae]) if parts[i_fmae] else 0.0
            fmfea_v = float(parts[i_fmfea]) if parts[i_fmfea] else 0.0
            fmaea_v = float(parts[i_fmaea]) if parts[i_fmaea] else 0.0
            if is_hc:
                fut_mfe_arr.append(fmfe_v)
                fut_mae_arr.append(fmae_v)
                fut_mfe_atr_arr.append(fmfea_v)
                fut_mae_atr_arr.append(fmaea_v)
            if thit:
                target_hit_cnt += 1
                btt_s = parts[i_btt]
                if btt_s:
                    btt_i = int(float(btt_s))
                    bars_to_target_hist[btt_i] += 1
                    btt_arr.append(float(btt_i))

            # Per-horizon updates
            c15 = c60 = c240 = False
            mfe15 = mae15 = mfe60 = mae60 = mfe240 = mae240 = 0.0
            to15 = to60 = to240 = ""

            for h in ME_HORIZONS:
                imfe, imae, imfea, imaea, itmfe, itmae, ito, iret, icomp, igap = h_idx[h]
                st = h_stats[h]
                ar = h_arrays[h]
                if parts[igap] == "1":
                    st["gap_contam"] += 1
                comp = parts[icomp] == "1"
                if not comp:
                    st["incomplete"] += 1
                    to_s = parts[ito]
                    if not to_s:
                        st["empty_touch"] += 1
                    continue
                st["complete"] += 1
                mfe_v = float(parts[imfe]) if parts[imfe] else 0.0
                mae_v = float(parts[imae]) if parts[imae] else 0.0
                mfea_v = float(parts[imfea]) if parts[imfea] else 0.0
                maea_v = float(parts[imaea]) if parts[imaea] else 0.0
                ret_v = float(parts[iret]) if parts[iret] else 0.0
                to_s = parts[ito]

                st["mfe_sum"] += mfe_v
                st["mae_sum"] += mae_v
                st["mfe_atr_sum"] += mfea_v
                st["mae_atr_sum"] += maea_v
                st["ret_sum"] += ret_v
                if ret_v > 0:
                    st["ret_pos"] += 1

                ar["mfe"].append(mfe_v)
                ar["mae"].append(mae_v)
                ar["mfe_atr"].append(mfea_v)
                ar["mae_atr"].append(maea_v)

                if parts[itmfe]:
                    tv = float(parts[itmfe])
                    st["tt_mfe_sum"] += tv
                    st["tt_mfe_n"] += 1
                    ar["tt_mfe"].append(tv)
                if parts[itmae]:
                    tv = float(parts[itmae])
                    st["tt_mae_sum"] += tv
                    st["tt_mae_n"] += 1
                    ar["tt_mae"].append(tv)

                if to_s == "FAV_FIRST":
                    st["fav_first"] += 1
                elif to_s == "ADV_FIRST":
                    st["adv_first"] += 1
                elif to_s == "SAME_BAR_BOTH":
                    st["same_bar_both"] += 1
                elif to_s == "NONE":
                    st["none"] += 1
                else:
                    st["empty_touch"] += 1

                if h == "15m":
                    c15 = True; mfe15 = mfea_v; mae15 = maea_v; to15 = to_s
                elif h == "60m":
                    c60 = True; mfe60 = mfea_v; mae60 = maea_v; to60 = to_s
                elif h == "240m":
                    c240 = True; mfe240 = mfea_v; mae240 = maea_v; to240 = to_s

            scomp = parts[i_scomp] == "1"
            ss4p = parts[i_ss4p] == "1"
            spnl_c = to_cents(parts[i_spnl]) if scomp and parts[i_spnl] else 0

            targets = [
                (by_year, yr),
                (by_session, sess),
                (by_source, src),
                (by_scale_dir, (scale, direc)),
            ]
            if src == "TRADING_PATTERN_INDEPENDENT":
                targets.append((by_indep_scale_dir, (scale, direc)))
                by_indep_match[parts[i_match] or "EMPTY"] += 1

            for bucket, key in targets:
                g = bucket.get(key)
                if g is None:
                    g = _new_grp()
                    bucket[key] = g
                g["n"] += 1
                if is_exec: g["exec"] += 1
                if is_cens: g["censored"] += 1
                if thit: g["target_hit"] += 1
                if is_hc:
                    g["hc"] += 1
                    g["fut_mfe_atr_sum"] += fmfea_v
                    g["fut_mae_atr_sum"] += fmaea_v
                if c15:
                    g["c15"] += 1; g["mfe15_sum"] += mfe15; g["mae15_sum"] += mae15
                    if to15 == "FAV_FIRST": g["fav15"] += 1
                    elif to15 == "ADV_FIRST": g["adv15"] += 1
                if c60:
                    g["c60"] += 1; g["mfe60_sum"] += mfe60; g["mae60_sum"] += mae60
                    if to60 == "FAV_FIRST": g["fav60"] += 1
                    elif to60 == "ADV_FIRST": g["adv60"] += 1
                    elif to60 == "SAME_BAR_BOTH": g["amb60"] += 1
                if c240:
                    g["c240"] += 1; g["mfe240_sum"] += mfe240; g["mae240_sum"] += mae240
                    if to240 == "FAV_FIRST": g["fav240"] += 1
                    elif to240 == "ADV_FIRST": g["adv240"] += 1
                    elif to240 == "SAME_BAR_BOTH": g["amb240"] += 1
                if scomp:
                    g["strat_done"] += 1
                    if ss4p: g["strat_s4p"] += 1
                    g["strat_pnl_cents"] += spnl_c

    # Finalize 8 horizons
    horizons_out: list[dict[str, Any]] = []
    for h in ME_HORIZONS:
        st = h_stats[h]
        ar = h_arrays[h]
        comp = st["complete"]
        mfe_q = _array_quantiles(ar["mfe"], 4)
        mae_q = _array_quantiles(ar["mae"], 4)
        mfea_q = _array_quantiles(ar["mfe_atr"], 4)
        maea_q = _array_quantiles(ar["mae_atr"], 4)
        tt_mfe_q = _array_quantiles(ar["tt_mfe"], 2)
        tt_mae_q = _array_quantiles(ar["tt_mae"], 2)
        horizons_out.append({
            "horizon": h,
            "total": total,
            "complete": comp,
            "coverage_rate": round(comp / total, 6) if total else 0.0,
            "incomplete": st["incomplete"],
            "censor_rate": round(st["incomplete"] / total, 6) if total else 0.0,
            "gap_contam": st["gap_contam"],
            "mfe_mean": round(st["mfe_sum"] / comp, 4) if comp else None,
            "mfe_median": mfe_q["median"],
            "mae_mean": round(st["mae_sum"] / comp, 4) if comp else None,
            "mae_median": mae_q["median"],
            "mfe_atr_mean": round(st["mfe_atr_sum"] / comp, 4) if comp else None,
            "mfe_atr_q25": mfea_q["q25"],
            "mfe_atr_median": mfea_q["median"],
            "mfe_atr_q75": mfea_q["q75"],
            "mfe_atr_p90": mfea_q["p90"],
            "mae_atr_mean": round(st["mae_atr_sum"] / comp, 4) if comp else None,
            "mae_atr_q25": maea_q["q25"],
            "mae_atr_median": maea_q["median"],
            "mae_atr_q75": maea_q["q75"],
            "mae_atr_p90": maea_q["p90"],
            "ret_mean": round(st["ret_sum"] / comp, 4) if comp else None,
            "ret_pos_rate": round(st["ret_pos"] / comp, 6) if comp else None,
            "fav_first": st["fav_first"],
            "adv_first": st["adv_first"],
            "same_bar_both": st["same_bar_both"],
            "none_touch": st["none"],
            "fav_first_rate": round(st["fav_first"] / comp, 6) if comp else 0.0,
            "adv_first_rate": round(st["adv_first"] / comp, 6) if comp else 0.0,
            "same_bar_both_rate": round(st["same_bar_both"] / comp, 6) if comp else 0.0,
            "none_rate": round(st["none"] / comp, 6) if comp else 0.0,
            "tt_mfe_mean": round(st["tt_mfe_sum"] / st["tt_mfe_n"], 2) if st["tt_mfe_n"] else None,
            "tt_mfe_median": tt_mfe_q["median"],
            "tt_mfe_q75": tt_mfe_q["q75"],
            "tt_mae_mean": round(st["tt_mae_sum"] / st["tt_mae_n"], 2) if st["tt_mae_n"] else None,
            "tt_mae_median": tt_mae_q["median"],
            "tt_mae_q75": tt_mae_q["q75"],
        })

    def _fin_grp(g: dict[str, Any]) -> dict[str, Any]:
        n = g["n"]
        hc = g["hc"]
        c15, c60, c240 = g["c15"], g["c60"], g["c240"]
        return {
            "n": n,
            "exec": g["exec"],
            "exec_rate": round(g["exec"] / n, 6) if n else 0.0,
            "censored": g["censored"],
            "censor_rate": round(g["censored"] / n, 6) if n else 0.0,
            "target_hit": g["target_hit"],
            "target_hit_rate": round(g["target_hit"] / hc, 6) if hc else 0.0,
            "fut_mfe_atr_mean": round(g["fut_mfe_atr_sum"] / hc, 4) if hc else None,
            "fut_mae_atr_mean": round(g["fut_mae_atr_sum"] / hc, 4) if hc else None,
            "c15": c15,
            "mfe15_mean": round(g["mfe15_sum"] / c15, 4) if c15 else None,
            "mae15_mean": round(g["mae15_sum"] / c15, 4) if c15 else None,
            "fav15_rate": round(g["fav15"] / c15, 6) if c15 else None,
            "adv15_rate": round(g["adv15"] / c15, 6) if c15 else None,
            "c60": c60,
            "mfe60_mean": round(g["mfe60_sum"] / c60, 4) if c60 else None,
            "mae60_mean": round(g["mae60_sum"] / c60, 4) if c60 else None,
            "fav60_rate": round(g["fav60"] / c60, 6) if c60 else None,
            "adv60_rate": round(g["adv60"] / c60, 6) if c60 else None,
            "amb60_rate": round(g["amb60"] / c60, 6) if c60 else None,
            "c240": c240,
            "mfe240_mean": round(g["mfe240_sum"] / c240, 4) if c240 else None,
            "mae240_mean": round(g["mae240_sum"] / c240, 4) if c240 else None,
            "fav240_rate": round(g["fav240"] / c240, 6) if c240 else None,
            "adv240_rate": round(g["adv240"] / c240, 6) if c240 else None,
            "amb240_rate": round(g["amb240"] / c240, 6) if c240 else None,
            "strat_done": g["strat_done"],
            "strat_s4p": g["strat_s4p"],
            "strat_pnl_usd": cents_to_float(g["strat_pnl_cents"]),
        }

    return {
        "total_rows": total,
        "elapsed_sec": round(time.monotonic() - t0, 2),
        "was_executed": was_exec_cnt,
        "horizon_complete_12bar": horizon_complete_cnt,
        "is_censored_total": is_censored_cnt,
        "censor_reasons": dict(censor_reasons),
        "max_horizon_complete_dist": dict(sorted(max_horizon_complete_cnt.items(), key=lambda kv: int(kv[0]) if kv[0].isdigit() else -1)),
        "target_hit_12bar": target_hit_cnt,
        "target_hit_12bar_rate": round(target_hit_cnt / horizon_complete_cnt, 6) if horizon_complete_cnt else 0.0,
        "core_12bar_distributions": {
            "FutureMFE": _array_quantiles(fut_mfe_arr, 4),
            "FutureMAE": _array_quantiles(fut_mae_arr, 4),
            "FutureMFE_ATR": _array_quantiles(fut_mfe_atr_arr, 4),
            "FutureMAE_ATR": _array_quantiles(fut_mae_atr_arr, 4),
            "BarsToTarget": _array_quantiles(btt_arr, 2),
        },
        "bars_to_target_hist": {str(k): v for k, v in sorted(bars_to_target_hist.items())},
        "horizons": horizons_out,
        "by_record_source": {
            k: _fin_grp(by_source[k])
            for k in ("RESEARCH_CANDIDATE", "RESEARCH_AND_TRADING_EXACT", "TRADING_PATTERN_INDEPENDENT")
            if k in by_source
        },
        "independent_trading_match_types": dict(by_indep_match),
        "independent_trading_by_scale_dir": [
            {"scale": sc, "direction": dr, **_fin_grp(by_indep_scale_dir[(sc, dr)])}
            for sc in PIVOT_SCALES
            for dr in ("BUY", "SELL")
            if (sc, dr) in by_indep_scale_dir
        ],
        "by_year": {k: _fin_grp(v) for k, v in sorted(by_year.items())},
        "by_session": {
            k: _fin_grp(by_session[k])
            for k in ("ASIA", "LONDON", "OVERLAP", "NEWYORK")
            if k in by_session
        },
        "by_scale_dir": [
            {"scale": sc, "direction": dr, **_fin_grp(by_scale_dir[(sc, dr)])}
            for sc in PIVOT_SCALES
            for dr in ("BUY", "SELL")
            if (sc, dr) in by_scale_dir
        ],
    }


def summarize_other_datasets(run_dir: Path, manifest: dict[str, Any]) -> dict[str, Any]:
    """Summarize DS-05c, DS-05d, DS-05e, DS-06, DS-06b, DS-06c, DS-06d, DS-06e, DS-06f, DS-07, DS-08, DS-09."""
    # DS-05c: SetupLifecycleEvents (27,196)
    ds05c_events: Counter[tuple[str, str]] = Counter()
    ds05c_steps: Counter[str] = Counter()
    ds05c_rows = 0
    for r in iter_csv_dicts(find_dataset_file(run_dir, "*SetupLifecycleEvents.csv"), ","):
        ds05c_rows += 1
        ds05c_events[(r["EventName"], r["Source"])] += 1
        ds05c_steps[r["Step"]] += 1

    # DS-05d & DS-05e
    ds05d = json.loads(find_dataset_file(run_dir, "RX_*_Manifest.json").read_text(encoding="utf-8-sig"))
    ds05e_text = find_dataset_file(run_dir, "RX_*_DatasetQualityReport.html").read_text(encoding="utf-8-sig")

    # DS-06: PositionOpenDataset (11,644)
    ds06_by_step: dict[int, dict[str, Any]] = defaultdict(lambda: {"n": 0, "buy": 0, "sell": 0, "stop_rows": 0, "s5_rows": 0, "pos_pnl_cents": 0, "dur_sum": 0.0, "dur_n": 0})
    ds06_join_status: Counter[str] = Counter()
    ds06_sessions: Counter[str] = Counter()
    for r in iter_csv_dicts(find_dataset_file(run_dir, "PositionOpenDataset_*.csv"), ","):
        st = int(r["StepNo"])
        a = ds06_by_step[st]
        a["n"] += 1
        if r["Signal"] == "BUY": a["buy"] += 1
        else: a["sell"] += 1
        if r["SetupFinalStop"] == "1": a["stop_rows"] += 1
        if r["SetupReachedStep5"] == "1": a["s5_rows"] += 1
        a["pos_pnl_cents"] += to_cents(r.get("PositionRealizedProfit", "0"))
        dm = safe_float(r.get("SetupDurationMin"))
        if dm is not None:
            a["dur_sum"] += dm
            a["dur_n"] += 1
        ds06_join_status[r.get("ResearchJoinStatus", "")] += 1
        ds06_sessions[r.get("SessionName", "")] += 1

    # DS-06b: Step1_OutcomeComparison (3,029)
    ds06b_groups: dict[tuple[str, str], dict[str, Any]] = defaultdict(lambda: {"n": 0, "pnl_cents": 0, "stops": 0})
    for r in iter_csv_dicts(find_dataset_file(run_dir, "Step1_OutcomeComparison_XAUUSD.csv"), ","):
        k = (r["OutcomeGroup"], r["Side"])
        ds06b_groups[k]["n"] += 1
        ds06b_groups[k]["pnl_cents"] += to_cents(r["FinalPnL"])
        if r["FinalEvent"] == "STOP":
            ds06b_groups[k]["stops"] += 1

    # DS-06c: Step1_OutcomeComparison_Summary (42 rows — keep all)
    ds06c_rows = list(iter_csv_dicts(find_dataset_file(run_dir, "Step1_OutcomeComparison_Summary_*.csv"), ","))

    # DS-06d: PositionOpenIndicatorStats (1,080 rows — summarize by Group×Side & keep key highlights)
    ds06d_all = list(iter_csv_dicts(find_dataset_file(run_dir, "PositionOpenIndicatorStats_*.csv"), ","))
    ds06d_by_group = Counter((r["Group"], r["Side"]) for r in ds06d_all)
    ds06d_indicators = sorted({r["Indicator"] for r in ds06d_all})

    # DS-06e: PositionOpenSummary.txt (UTF-16)
    ds06e_raw = find_dataset_file(run_dir, "PositionOpenSummary_*.txt").read_bytes()
    ds06e_text = ds06e_raw.decode("utf-16", errors="replace") if ds06e_raw[:2] in (b"\xff\xfe", b"\xfe\xff") else ds06e_raw.decode("utf-8-sig", errors="replace")
    ds06e_kv: list[tuple[str, str]] = []
    for line in ds06e_text.splitlines():
        if ":" in line and not line.startswith("==="):
            k, v = line.split(":", 1)
            if k.strip() and v.strip():
                ds06e_kv.append((k.strip(), v.strip()))

    # DS-06f: ProfileStats (4 rows — keep all)
    ds06f_rows = list(iter_csv_dicts(find_dataset_file(run_dir, "ProfileStats_*.csv"), ","))

    # DS-07: StepPlacementResearch (11,644 rows — per-step placement & slippage/gap/recovery stats)
    ds07_by_step: dict[int, dict[str, list[float]]] = defaultdict(lambda: defaultdict(list))
    ds07_rsi_gate: Counter[tuple[int, str]] = Counter()
    for r in iter_csv_dicts(find_dataset_file(run_dir, "StepPlacementResearch_*.csv"), ","):
        st = int(r["StepNo"])
        for col in ("AdverseFillVsPlannedATR", "StepGapFromPrevATR", "RecoveryToActualBEATR", "RecoveryToCurrentTargetATR", "MinutesSincePrevStep", "BaseATRDistance"):
            v = safe_float(r.get(col))
            if v is not None:
                ds07_by_step[st][col].append(v)
        ds07_rsi_gate[(st, r.get("RSIGatePassed", ""))] += 1

    ds07_summary = []
    for st in sorted(ds07_by_step):
        d = ds07_by_step[st]
        adv = describe_values(d["AdverseFillVsPlannedATR"], 4)
        gap = describe_values(d["StepGapFromPrevATR"], 4)
        rec_be = describe_values(d["RecoveryToActualBEATR"], 4)
        rec_tp = describe_values(d["RecoveryToCurrentTargetATR"], 4)
        mins = describe_values(d["MinutesSincePrevStep"], 2)
        ds07_summary.append({
            "step": st,
            "n": adv["n"],
            "adv_fill_atr_mean": adv["mean"],
            "adv_fill_atr_median": adv["median"],
            "gap_prev_atr_mean": gap["mean"],
            "gap_prev_atr_median": gap["median"],
            "rec_be_atr_mean": rec_be["mean"],
            "rec_be_atr_median": rec_be["median"],
            "rec_tp_atr_mean": rec_tp["mean"],
            "mins_prev_median": mins["median"],
            "mins_prev_p90": mins["p90"],
            "rsi_gate_pass": ds07_rsi_gate[(st, "1")],
        })

    # DS-08: CF_events_m0.csv (5,742 rows)
    ds08_by_session: dict[str, dict[str, Any]] = defaultdict(lambda: {"n": 0, "buy": 0, "sell": 0, "spread_sum": 0.0, "atr_sum": 0.0, "adx_sum": 0.0, "rsi_sum": 0.0, "ema_dist_sum": 0.0})
    ds08_by_hour: Counter[int] = Counter()
    for r in iter_csv_dicts(find_dataset_file(run_dir, "CF_events_*.csv"), ";"):
        sess = r.get("Session", "Unknown") or "Unknown"
        a = ds08_by_session[sess]
        a["n"] += 1
        if r.get("Direction") == "BUY": a["buy"] += 1
        else: a["sell"] += 1
        a["spread_sum"] += safe_float(r.get("SpreadPoints")) or 0.0
        a["atr_sum"] += safe_float(r.get("ATR")) or 0.0
        a["adx_sum"] += safe_float(r.get("ADX")) or 0.0
        a["rsi_sum"] += safe_float(r.get("RSI")) or 0.0
        a["ema_dist_sum"] += safe_float(r.get("EMA200DistATR")) or 0.0
        hr = safe_int(r.get("OpenHour"))
        if hr is not None:
            ds08_by_hour[hr] += 1

    ds08_summary = []
    for sess, a in sorted(ds08_by_session.items(), key=lambda kv: -kv[1]["n"]):
        n = a["n"]
        ds08_summary.append({
            "session": sess,
            "n": n,
            "buy": a["buy"],
            "sell": a["sell"],
            "spread_mean": round(a["spread_sum"] / n, 2),
            "atr_mean": round(a["atr_sum"] / n, 4),
            "adx_mean": round(a["adx_sum"] / n, 2),
            "rsi_mean": round(a["rsi_sum"] / n, 2),
            "ema_dist_atr_mean": round(a["ema_dist_sum"] / n, 4),
        })

    # DS-09: PERF_AUDIT (76 rows — keep ALL: FUNCTION sorted by total_us desc, then OP/COUNTER by calls desc)
    ds09_rows = []
    for r in iter_csv_dicts(find_dataset_file(run_dir, "PERF_AUDIT_*.csv"), ","):
        tot_us = safe_int(r.get("total_us"))
        ds09_rows.append({
            "record_type": r["record_type"],
            "name": r["name"],
            "calls": safe_int(r.get("calls")) or 0,
            "total_us": tot_us,
            "total_sec": round(tot_us / 1_000_000.0, 4) if tot_us is not None else None,
            "avg_us": safe_float(r.get("avg_us")),
            "max_us": safe_int(r.get("max_us")),
            "deinit_reason": safe_int(r.get("deinit_reason")),
        })
    ds09_rows.sort(key=lambda x: (0 if x["record_type"] == "FUNCTION" else 1, -(x["total_us"] or 0), -x["calls"]))

    return {
        "ds05c": {
            "total_rows": ds05c_rows,
            "by_event_source": [
                {"event": k[0], "source": k[1], "count": v}
                for k, v in sorted(ds05c_events.items(), key=lambda kv: -kv[1])
            ],
            "by_step": dict(sorted(ds05c_steps.items())),
        },
        "ds05d": {
            "schema_version": ds05d.get("schema_version"),
            "layer_version": ds05d.get("layer_version"),
            "rows": ds05d.get("rows"),
            "events": ds05d.get("events"),
            "mtf_layout": ds05d.get("mtf_layout"),
            "capture_policy": json.dumps(ds05d.get("capture_policy", {}), ensure_ascii=False),
        },
        "ds05e_excerpt": ds05e_text.strip(),
        "ds06": {
            "by_step": [
                {
                    "step": st,
                    "n": d["n"],
                    "buy": d["buy"],
                    "sell": d["sell"],
                    "stop_rows": d["stop_rows"],
                    "stop_rate": round(d["stop_rows"] / d["n"], 6) if d["n"] else 0.0,
                    "s5_rows": d["s5_rows"],
                    "pos_pnl_usd": cents_to_float(d["pos_pnl_cents"]),
                    "dur_min_mean": round(d["dur_sum"] / d["dur_n"], 2) if d["dur_n"] else None,
                }
                for st, d in sorted(ds06_by_step.items())
            ],
            "join_status": dict(ds06_join_status),
            "sessions": dict(ds06_sessions),
        },
        "ds06b": [
            {
                "group": k[0],
                "side": k[1],
                "n": v["n"],
                "stops": v["stops"],
                "pnl_usd": cents_to_float(v["pnl_cents"]),
            }
            for k, v in sorted(ds06b_groups.items())
        ],
        "ds06c": ds06c_rows,
        "ds06d": {
            "total_rows": len(ds06d_all),
            "by_group_side": [{"group": k[0], "side": k[1], "rows": v} for k, v in sorted(ds06d_by_group.items())],
            "indicators": ds06d_indicators,
        },
        "ds06e_kv": ds06e_kv,
        "ds06f": ds06f_rows,
        "ds07": ds07_summary,
        "ds08": {"by_session": ds08_summary, "by_hour": {str(k): v for k, v in sorted(ds08_by_hour.items())}},
        "ds09": ds09_rows,
    }


def run_all_streaming(run_dir: Path, manifest: dict[str, Any]) -> dict[str, Any]:
    return {
        "ds02": stream_ds02(run_dir),
        "ds04": stream_ds04(run_dir),
        "other": summarize_other_datasets(run_dir, manifest),
    }
