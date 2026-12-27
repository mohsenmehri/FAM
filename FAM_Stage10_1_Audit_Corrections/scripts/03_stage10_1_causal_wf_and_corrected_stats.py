#!/usr/bin/env python3
"""
FAM Stage 10.1 — Script 03: Strictly Causal Nested Walk-Forward (CloseTime + Resolved R36),
Threshold Plateaus, CSCV PBO, Paired Block Bootstrap & Multiple-Testing WITH Freed Slots
===========================================================================================
Covers Independent Audit Items #4 and #8.
EXPLICIT SCIENTIFIC DISCLOSURE:
  2014-2026 history was inspected in Stages 1-10 and is NOT an untouched Holdout.
  All subset metrics are HISTORICAL_OBSERVED_SUBSET_WITH_FREED_SLOTS, NOT real MT5 backtests.
  R36 is a single-setup modeled gross path, NOT a full account-level margin simulation.

Outputs in FAM_Stage10_1_Audit_Corrections/results/:
  - 03_stage10_1_causal_nested_wf_summary.csv
  - 03_stage10_1_causal_nested_wf_fold_details.csv
  - 03_stage10_1_threshold_sensitivity_with_freed_slots.csv
  - 03_stage10_1_cscv_pbo_and_multiple_testing_with_freed_slots.csv
  - 03_stage10_1_paired_block_bootstrap_with_freed_slots.csv
  - 03_stage10_1_overfitting_summary.json
"""

import csv
import gzip
import importlib.util
import itertools
import json
import math
import random
from collections import Counter, defaultdict
from pathlib import Path
from typing import Callable, Dict, List, Optional, Tuple

REPO_ROOT = Path(__file__).resolve().parents[2]
OUT_DIR = REPO_ROOT / "FAM_Stage10_1_Audit_Corrections" / "results"
CACHE_PATH = Path("/tmp/stage10_1_audited_cache.json.gz")

S10_S03_PATH = REPO_ROOT / "FAM_Stage10_Advanced_Adaptive_Filter_Discovery" / "scripts" / "03_stage10_candidate_design_and_multicriteria_ranking.py"
S101_S02_PATH = REPO_ROOT / "FAM_Stage10_1_Audit_Corrections" / "scripts" / "02_stage10_1_recompute_all_candidates_with_freed_slots.py"

_sp1 = importlib.util.spec_from_file_location("s10_s03_ro2", S10_S03_PATH)
s03 = importlib.util.module_from_spec(_sp1)
_sp1.loader.exec_module(s03)

_sp2 = importlib.util.spec_from_file_location("s101_s02_ro", S101_S02_PATH)
s101_s02 = importlib.util.module_from_spec(_sp2)
_sp2.loader.exec_module(s101_s02)


def write_csv(path: Path, rows: List[dict], fieldnames: Optional[List[str]] = None) -> None:
    if not rows:
        return
    if fieldnames is None:
        fieldnames = list(rows[0].keys())
    with path.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=fieldnames, extrasaction="ignore")
        w.writeheader()
        for r in rows:
            clean = {}
            for k in fieldnames:
                v = r.get(k, "")
                if v is None:
                    clean[k] = ""
                elif isinstance(v, float):
                    clean[k] = "" if not math.isfinite(v) else f"{v:.8g}"
                else:
                    clean[k] = v
            w.writerow(clean)


def bh_fdr(pvals: List[float]) -> List[float]:
    m = len(pvals)
    order = sorted(range(m), key=lambda i: pvals[i])
    q = [1.0] * m
    run_min = 1.0
    for rank_idx in range(m - 1, -1, -1):
        val = pvals[order[rank_idx]] * m / (rank_idx + 1)
        run_min = min(run_min, val)
        q[order[rank_idx]] = min(1.0, max(0.0, run_min))
    return q


def holm_bonf(pvals: List[float]) -> List[float]:
    m = len(pvals)
    order = sorted(range(m), key=lambda i: pvals[i])
    out = [1.0] * m
    run_max = 0.0
    for rank_idx, orig_i in enumerate(order):
        val = pvals[orig_i] * (m - rank_idx)
        run_max = max(run_max, val)
        out[orig_i] = min(1.0, max(0.0, run_max))
    return out


def quick_metrics(trades: List[dict]) -> dict:
    n = len(trades)
    wins = sum(r["Win"] for r in trades)
    stops = sum(r["Stop"] for r in trades)
    s4 = sum(r["S4"] for r in trades)
    s5 = sum(r["S5"] for r in trades)
    net = sum(r["FinalProfit"] for r in trades)
    gp = sum(max(0.0, r["FinalProfit"]) for r in trades)
    gl = sum(max(0.0, -r["FinalProfit"]) for r in trades)
    r900 = sum(r["R36_GE900"] for r in trades if r["Stop"] == 1)
    r10k = sum(r["R36_GE10000"] for r in trades if r["Stop"] == 1)
    worst_r36 = max((r["R36_MinGrossLoss"] for r in trades if r["Stop"] == 1), default=0.0)
    dd, _ = s101_s02.realized_balance_dd_closetime(trades) if trades else (0.0, 0.0)
    return {
        "N": n, "Wins": wins, "Stops": stops,
        "StopPct": (100.0 * stops / n) if n else None,
        "S4Pct": (100.0 * s4 / n) if n else None,
        "S5Pct": (100.0 * s5 / n) if n else None,
        "Net": net, "PF": (gp / gl) if gl > 0 else None, "BalDD": dd,
        "R36_GE900": r900, "R36_GE10000": r10k, "Worst_R36": worst_r36,
    }


def causal_train_metrics(trades: List[dict], t_cut: str) -> dict:
    """
    Audit Item #4 STRICT CAUSAL AVAILABILITY FILTER:
      - Trade realized outcome included ONLY if CloseTime < t_cut
      - R36 path outcome included ONLY if R36_Status == 'MODEL_TARGET_HIT' AND R36_EndTime < t_cut
        (ANY EOT_CENSORED or unresolved cross-boundary R36 path is strictly masked = 0!)
    """
    elig = [r for r in trades if r["CloseTime"] < t_cut]
    net = sum(r["FinalProfit"] for r in elig)
    stops = sum(r["Stop"] for r in elig)
    known_r900 = sum(
        r["R36_GE900"] for r in elig
        if r["Stop"] == 1 and r["R36_Status"] == "MODEL_TARGET_HIT" and r["R36_EndTime"] < t_cut
    )
    known_r10k = sum(
        r["R36_GE10000"] for r in elig
        if r["Stop"] == 1 and r["R36_Status"] == "MODEL_TARGET_HIT" and r["R36_EndTime"] < t_cut
    )
    masked_r36 = sum(
        1 for r in elig
        if r["Stop"] == 1 and not (r["R36_Status"] == "MODEL_TARGET_HIT" and r["R36_EndTime"] < t_cut)
    )
    return {
        "N": len(elig), "Net": net, "Stops": stops,
        "Known_R36_GE900": known_r900, "Known_R36_GE10000": known_r10k,
        "Masked_Unresolved_R36": masked_r36,
    }


def make_months_list() -> List[str]:
    out = []
    for y in range(2014, 2027):
        max_m = 8 if y == 2026 else 12
        for m in range(1, max_m + 1):
            out.append(f"{y:04d}-{m:02d}")
    return out


def evidence_label(diff_net: float, ci_lo: float, p_raw: float, q_bh: float, p_maxt: float) -> str:
    if diff_net <= 0.0:
        return "NO_ADVANTAGE_NEGATIVE_OR_ZERO"
    if p_maxt < 0.05 and q_bh < 0.05 and ci_lo > 0.0:
        return "STRONG_SURVIVES_FWER_AND_FDR"
    if q_bh < 0.05 and ci_lo > 0.0:
        return "MODERATE_SURVIVES_BH_FDR_ONLY"
    if p_raw < 0.05 and ci_lo > 0.0:
        return "WEAK_RAW_BOOTSTRAP_ONLY_FAILS_MULTI_TEST"
    return "INSUFFICIENT_STATISTICAL_EVIDENCE"


def main() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    print("[S10.1-03] Loading audited cache (WITH ALL FREED SLOTS INCLUDED) ...")
    with gzip.open(CACHE_PATH, "rt", encoding="utf-8") as gz:
        cache = json.load(gz)
    features: Dict[int, dict] = {int(k): v for k, v in cache["features"].items()}
    observed: Dict[int, dict] = {int(k): v for k, v in cache["observed"].items()}
    build_exec_sids: Dict[str, List[int]] = cache["build_exec_sids"]

    # FULL observed completed trade pool INCLUDING ALL Freed Slots (2,824 trades!)
    pool_all = [r for r in observed.values() if r["Complete"] == 1]
    assert len(pool_all) == 2824

    months = make_months_list()
    month_to_idx = {m: i for i, m in enumerate(months)}
    n_months = len(months)
    assert n_months == 152

    # =========================================================================
    # PART 1: STRICTLY CAUSAL NESTED EXPANDING WALK-FORWARD (2018-2026)
    # =========================================================================
    print("[S10.1-03] Part 1: Strictly Causal Nested Expanding Walk-Forward (CloseTime + Resolved R36, WITH Freed Slots) ...")

    def build_family_grids() -> Dict[str, List[Tuple[str, Callable[[dict], bool]]]]:
        grids: Dict[str, List[Tuple[str, Callable[[dict], bool]]]] = {}
        g1 = []
        for ema_l in (18, 19, 20, 21, 22):
            for gn in (1, 2):
                lbl = f"Orig=HC4PM30_NoSteamP|Rel=EMA<={ema_l}&Gann>={gn}"
                def mk1(el=ema_l, g=gn):
                    return lambda f: s03.valid_s7(f) and s03.dbps_le(f, 26.0) and (
                        (s03.is_orig_band(f) and (s03.hc1_core(f) or s03.exh_ema(f, 20) or s03.mild_slp_30_ema(f, 20)) and (not s03.veto_steam_p(f)))
                        or (s03.is_relax_band(f, -0.80) and s03.hb_core(f) and f["S7_EMAs_Ag24"] <= el and f["S7_Gann_HTF4_Aligned"] >= g)
                    )
                g1.append((lbl, mk1()))
        grids["Fam1_FreedSafe_75pct"] = g1

        g2 = []
        for ema_l in (18, 19, 20, 21, 22):
            for gn in (1, 2):
                lbl = f"Orig=HC4PM30|Rel=EMA<={ema_l}&Gann>={gn}"
                def mk2(el=ema_l, g=gn):
                    return lambda f: s03.valid_s7(f) and s03.dbps_le(f, 26.0) and (
                        (s03.is_orig_band(f) and (s03.hc1_core(f) or s03.exh_ema(f, 20) or s03.mild_slp_30_ema(f, 20)))
                        or (s03.is_relax_band(f, -0.80) and s03.hb_core(f) and f["S7_EMAs_Ag24"] <= el and f["S7_Gann_HTF4_Aligned"] >= g)
                    )
                g2.append((lbl, mk2()))
        grids["Fam2_HC4PM30_Gann_85_90pct"] = g2

        g3 = []
        for ema_l in (19, 20, 21):
            for m5_l in (2.5, 3.0, 3.5, 4.0):
                lbl = f"Orig=HC4PM30|Rel=EMA<={ema_l}&M5E200<={m5_l}"
                def mk3(el=ema_l, ml=m5_l):
                    return lambda f: s03.valid_s7(f) and f["S11_M5_E200_Valid"] and s03.dbps_le(f, 26.0) and (
                        (s03.is_orig_band(f) and (s03.hc1_core(f) or s03.exh_ema(f, 20) or s03.mild_slp_30_ema(f, 20)))
                        or (s03.is_relax_band(f, -0.80) and s03.hb_core(f) and f["S7_EMAs_Ag24"] <= el and f["S11_M5_AgEMA200_ATR"] <= ml)
                    )
                g3.append((lbl, mk3()))
        grids["Fam3_HC4PM30_M5E200_90pct"] = g3

        g4 = []
        for fs_e in (21, 22, 23):
            for mode in ("NotFS_E200eq4_G0", "NotFS_G0", "EMA_OR_Gann1"):
                lbl = f"Orig=HB5M30_NoFS{fs_e}|Rel={mode}(e={fs_e})"
                def mk4(fe=fs_e, md=mode):
                    def _fn(f):
                        if not (s03.valid_s7(f) and s03.dbps_le(f, 26.0)):
                            return False
                        fs_v = (f["S7_EMAs_Ag24"] >= fe and f["S7_HTF_PriceAgEMA200"] == 4 and f["S7_Gann_HTF4_Aligned"] == 0)
                        if s03.is_orig_band(f):
                            return (s03.hb_core(f) or s03.mild_slp_30_ema(f, 20)) and not (f["S4_M15_ADX_AgainstOnly"] > 30.0 and fs_v)
                        if s03.is_relax_band(f, -0.80) and s03.hb_core(f):
                            if md == "NotFS_E200eq4_G0":
                                return not fs_v
                            if md == "NotFS_G0":
                                return not (f["S7_EMAs_Ag24"] >= fe and f["S7_Gann_HTF4_Aligned"] == 0)
                            return (f["S7_EMAs_Ag24"] <= fe - 1) or (f["S7_Gann_HTF4_Aligned"] >= 1)
                        return False
                    return _fn
                g4.append((lbl, mk4()))
        grids["Fam4_Expansion_GT100pct"] = g4
        return grids

    outer_years = list(range(2018, 2027))
    fam_grids = build_family_grids()
    nwf_fold_rows = []
    nwf_summary_rows = []

    # Real Executed MT5 Benchmarks on exact 2018-2026 OOS window
    for b_key, lbl in [
        ("S7_R0_CONTROL",   "REAL_MT5_R0_CONTROL_2018_2026"),
        ("S7_HC4",          "REAL_MT5_HC4_2018_2026"),
        ("S7_HC6_STEAM",    "REAL_MT5_HC6_STEAM_2018_2026"),
        ("S7_HB5",          "REAL_MT5_HB5_2018_2026"),
        ("S7_HB5_T01_SOFT", "REAL_MT5_HB5_T01_SOFT_2018_2026"),
    ]:
        exec_set = set(build_exec_sids[b_key])
        sub = [r for r in pool_all if r["SignalID"] in exec_set and r["Year"] >= 2018]
        qm = quick_metrics(sub)
        pos_f = sum(1 for y in outer_years if sum(r["FinalProfit"] for r in sub if r["Year"] == y) > 0)
        nwf_summary_rows.append({
            "FamilyOrBench": lbl,
            "InnerObjectiveMode": "FIXED_REAL_MT5_BENCHMARK",
            "OuterFolds": len(outer_years),
            "OOS_N": qm["N"], "OOS_Wins": qm["Wins"], "OOS_Stops": qm["Stops"],
            "OOS_StopPct": qm["StopPct"], "OOS_S4Pct": qm["S4Pct"], "OOS_S5Pct": qm["S5Pct"],
            "OOS_Net_USD": qm["Net"], "OOS_PF": qm["PF"], "OOS_BalDD_CloseTime_USD": qm["BalDD"],
            "OOS_R36_GE900": qm["R36_GE900"], "OOS_R36_GE10000": qm["R36_GE10000"],
            "OOS_PositiveFolds": pos_f,
            "Modal_InnerParam": "FIXED", "InnerParam_ModalFreq": "9/9",
            "Total_Masked_Unresolved_R36_AcrossFolds": 0,
            "OracleBestFixed_OOSNet": qm["Net"], "NestedOOS_vs_Oracle_Ratio": 1.0,
        })

    for obj_mode in ("CAUSAL_RESOLVED_R36", "PURE_REALIZED_NO_R36"):
        for fam_name, grid in fam_grids.items():
            # Precompute full passing trade list per config (WITH Freed Slots!)
            pass_by_cfg = {lbl: [r for r in pool_all if fn(features[r["SignalID"]])] for lbl, fn in grid}
            oos_trades_all = []
            chosen_labels = []
            pos_folds = 0
            total_masked = 0

            for test_y in outer_years:
                t_cut = f"{test_y:04d}.01.01 00:00:00"
                t_next = f"{test_y + 1:04d}.01.01 00:00:00"
                best_lbl = None
                best_obj = -1e18
                best_masked = 0
                for lbl, _ in grid:
                    cm = causal_train_metrics(pass_by_cfg[lbl], t_cut)
                    if obj_mode == "CAUSAL_RESOLVED_R36":
                        obj = cm["Net"] - 500.0 * cm["Known_R36_GE10000"] - 40.0 * cm["Known_R36_GE900"] - 20.0 * cm["Stops"]
                    else:
                        obj = cm["Net"] - 20.0 * cm["Stops"]
                    if obj > best_obj:
                        best_obj = obj
                        best_lbl = lbl
                        best_masked = cm["Masked_Unresolved_R36"]
                chosen_labels.append(best_lbl)
                total_masked += best_masked
                te = [r for r in pass_by_cfg[best_lbl] if t_cut <= r["SignalTime"] < t_next]
                oos_trades_all.extend(te)
                qm_te = quick_metrics(te)
                if qm_te["Net"] > 0:
                    pos_folds += 1
                nwf_fold_rows.append({
                    "InnerObjectiveMode": obj_mode,
                    "Family": fam_name,
                    "TestYear": test_y,
                    "TrainBoundary_Exclusive": t_cut,
                    "ChosenInnerConfig": best_lbl,
                    "InnerObjective": round(best_obj, 2),
                    "Masked_Unresolved_R36_InTrain": best_masked,
                    "OOS_N": qm_te["N"], "OOS_Wins": qm_te["Wins"], "OOS_Stops": qm_te["Stops"],
                    "OOS_Net_USD": round(qm_te["Net"], 2), "OOS_PF": qm_te["PF"],
                    "OOS_R36_GE900": qm_te["R36_GE900"], "OOS_R36_GE10000": qm_te["R36_GE10000"],
                })

            qm_oos = quick_metrics(oos_trades_all)
            modal_cfg, modal_cnt = Counter(chosen_labels).most_common(1)[0]
            oracle_best = max(
                sum(r["FinalProfit"] for r in pass_by_cfg[lbl] if r["Year"] >= 2018)
                for lbl, _ in grid
            )
            nwf_summary_rows.append({
                "FamilyOrBench": fam_name,
                "InnerObjectiveMode": obj_mode,
                "OuterFolds": len(outer_years),
                "OOS_N": qm_oos["N"], "OOS_Wins": qm_oos["Wins"], "OOS_Stops": qm_oos["Stops"],
                "OOS_StopPct": qm_oos["StopPct"], "OOS_S4Pct": qm_oos["S4Pct"], "OOS_S5Pct": qm_oos["S5Pct"],
                "OOS_Net_USD": qm_oos["Net"], "OOS_PF": qm_oos["PF"], "OOS_BalDD_CloseTime_USD": qm_oos["BalDD"],
                "OOS_R36_GE900": qm_oos["R36_GE900"], "OOS_R36_GE10000": qm_oos["R36_GE10000"],
                "OOS_PositiveFolds": pos_folds,
                "Modal_InnerParam": modal_cfg, "InnerParam_ModalFreq": f"{modal_cnt}/9",
                "Total_Masked_Unresolved_R36_AcrossFolds": total_masked,
                "OracleBestFixed_OOSNet": oracle_best,
                "NestedOOS_vs_Oracle_Ratio": (qm_oos["Net"] / oracle_best) if oracle_best > 0 else None,
            })

    write_csv(OUT_DIR / "03_stage10_1_causal_nested_wf_summary.csv", nwf_summary_rows)
    write_csv(OUT_DIR / "03_stage10_1_causal_nested_wf_fold_details.csv", nwf_fold_rows)

    print("\n=== STRICTLY CAUSAL NESTED WALK-FORWARD SUMMARY (2018–2026, WITH FREED SLOTS) ===")
    for r in nwf_summary_rows:
        print(f"  {r['InnerObjectiveMode']:24s} | {r['FamilyOrBench']:31s} | W={r['OOS_Wins']:4d} S={r['OOS_Stops']:2d}({r['OOS_StopPct']:.2f}%) "
              f"Net={r['OOS_Net_USD']:+7.1f} PF={r['OOS_PF']:.2f} DD={r['OOS_BalDD_CloseTime_USD']:5.1f} R10k={r['OOS_R36_GE10000']} "
              f"Pos={r['OOS_PositiveFolds']}/9 Stab={r['InnerParam_ModalFreq']} MaskedR36={r['Total_Masked_Unresolved_R36_AcrossFolds']}")

    # =========================================================================
    # PART 2: THRESHOLD SENSITIVITY PLATEAUS (WITH FREED SLOTS & CLOSETIME DD)
    # =========================================================================
    print("\n[S10.1-03] Part 2: Re-running Threshold Sensitivity Plateaus (55 points, WITH Freed Slots) ...")
    sens_rows = []

    def eval_sweep(sweep_name: str, param_name: str, pval: float, fn: Callable[[dict], bool]) -> dict:
        sub = [r for r in pool_all if fn(features[r["SignalID"]])]
        qm = quick_metrics(sub)
        return {
            "SweepGroup": sweep_name, "Parameter": param_name, "ParamValue": pval,
            "Completed_WithFS": qm["N"], "Wins": qm["Wins"], "Stops": qm["Stops"],
            "StopPct": qm["StopPct"], "S4Pct": qm["S4Pct"], "S5Pct": qm["S5Pct"],
            "Net_USD": qm["Net"], "PF": qm["PF"], "BalDD_CloseTime_USD": qm["BalDD"],
            "R36_GE900": qm["R36_GE900"], "R36_GE10000": qm["R36_GE10000"], "Worst_R36": qm["Worst_R36"],
        }

    sweeps = [
        ("S1_RelaxBand_EMA24_Max_Gann1", "EMA24_Max", [16, 17, 18, 19, 20, 21, 22, 23, 24],
         lambda v: (lambda f: s03.valid_s7(f) and s03.dbps_le(f, 26.0) and (
             (s03.is_orig_band(f) and (s03.hc1_core(f) or s03.exh_ema(f, 20) or s03.mild_slp_30_ema(f, 20)))
             or (s03.is_relax_band(f, -0.80) and s03.hb_core(f) and f["S7_EMAs_Ag24"] <= v and f["S7_Gann_HTF4_Aligned"] >= 1)))),
        ("S2_RelaxBand_EMA24_Max_Gann2", "EMA24_Max", [16, 17, 18, 19, 20, 21, 22, 23, 24],
         lambda v: (lambda f: s03.valid_s7(f) and s03.dbps_le(f, 26.0) and (
             (s03.is_orig_band(f) and (s03.hc1_core(f) or s03.exh_ema(f, 20) or s03.mild_slp_30_ema(f, 20)))
             or (s03.is_relax_band(f, -0.80) and s03.hb_core(f) and f["S7_EMAs_Ag24"] <= v and f["S7_Gann_HTF4_Aligned"] >= 2)))),
        ("S3_RelaxBand_Gann4_Min_EMA20", "Gann_HTF4_Min", [0, 1, 2, 3, 4],
         lambda v: (lambda f: s03.valid_s7(f) and s03.dbps_le(f, 26.0) and (
             (s03.is_orig_band(f) and (s03.hc1_core(f) or s03.exh_ema(f, 20) or s03.mild_slp_30_ema(f, 20)))
             or (s03.is_relax_band(f, -0.80) and s03.hb_core(f) and f["S7_EMAs_Ag24"] <= 20 and f["S7_Gann_HTF4_Aligned"] >= v)))),
        ("S4_FullStack_EMA24_Min_D6", "FullStack_EMA24_Min", [19, 20, 21, 22, 23, 24],
         lambda v: (lambda f: s03.valid_s7(f) and s03.dbps_le(f, 26.0) and (
             (s03.is_orig_band(f) and (s03.hb_core(f) or s03.mild_slp_30_ema(f, 20)) and not (f["S4_M15_ADX_AgainstOnly"] > 30.0 and f["S7_EMAs_Ag24"] >= v and f["S7_HTF_PriceAgEMA200"] == 4 and f["S7_Gann_HTF4_Aligned"] == 0))
             or (s03.is_relax_band(f, -0.80) and s03.hb_core(f) and not (f["S7_EMAs_Ag24"] >= v and f["S7_HTF_PriceAgEMA200"] == 4 and f["S7_Gann_HTF4_Aligned"] == 0))))),
        ("S5_RelaxBand_RSI_Upper_C2", "RSI_M5_Upper", [-1.20, -1.10, -1.00, -0.90, -0.85, -0.80],
         lambda v: (lambda f: s03.valid_s7(f) and s03.dbps_le(f, 26.0) and (
             (s03.is_orig_band(f) and (s03.hc1_core(f) or s03.exh_ema(f, 20) or s03.mild_slp_30_ema(f, 20)))
             or (s03.is_relax_band(f, v) and s03.hb_core(f) and f["S7_EMAs_Ag24"] <= 21 and f["S7_Gann_HTF4_Aligned"] >= 1)))),
        ("S6_MildSlp30_M30Slope_Max", "M30_Slope_Max", [0.8, 1.0, 1.2, 1.4, 1.6, 2.0],
         lambda v: (lambda f: s03.valid_s7(f) and s03.dbps_le(f, 26.0) and (
             (s03.is_orig_band(f) and (s03.hc1_core(f) or s03.exh_ema(f, 20) or (f["S4_M15_ADX_AgainstOnly"] <= 30.0 and f["S4_M30_ADXSlope5"] <= v and f["S7_EMAs_Ag24"] <= 20)))
             or (s03.is_relax_band(f, -0.80) and s03.hb_core(f) and f["S7_EMAs_Ag24"] <= 21 and f["S7_Gann_HTF4_Aligned"] >= 1)))),
        ("S7_D8_M5_AgEMA200_Max", "M5_AgEMA200_Max", [2.5, 3.0, 3.5, 4.0, 4.5, 5.0, 6.0, 8.0, 99.0],
         lambda v: (lambda f: s03.valid_s7(f) and f["S11_M5_E200_Valid"] and s03.dbps_le(f, 26.0) and (
             (s03.is_orig_band(f) and (s03.hb_core(f) or s03.mild_slp_30_ema(f, 20)) and not (f["S4_M15_ADX_AgainstOnly"] > 30.0 and s03.veto_fullstack(f)))
             or (s03.is_relax_band(f, -0.80) and s03.hb_core(f) and not (f["S7_EMAs_Ag24"] >= 22 and (f["S7_Gann_HTF4_Aligned"] == 0 or f["S11_M5_AgEMA200_ATR"] > v)))))),
        ("S8_D_bps_Cap_C2", "D_bps_Max", [18.0, 20.0, 22.0, 24.0, 26.0, 28.0, 30.0],
         lambda v: (lambda f: s03.valid_s7(f) and s03.dbps_le(f, v) and (
             (s03.is_orig_band(f) and (s03.hc1_core(f) or s03.exh_ema(f, 20) or s03.mild_slp_30_ema(f, 20)))
             or (s03.is_relax_band(f, -0.80) and s03.hb_core(f) and f["S7_EMAs_Ag24"] <= 21 and f["S7_Gann_HTF4_Aligned"] >= 1)))),
    ]
    for sname, pname, grid_vals, mkfn in sweeps:
        grp = [eval_sweep(sname, pname, pv, mkfn(pv)) for pv in grid_vals]
        for i, row in enumerate(grp):
            d_prev = (row["Net_USD"] - grp[i - 1]["Net_USD"]) if i > 0 else 0.0
            d_next = (grp[i + 1]["Net_USD"] - row["Net_USD"]) if i + 1 < len(grp) else 0.0
            row["DeltaNet_FromPrev"] = d_prev
            row["DeltaNet_ToNext"] = d_next
            row["CliffFlag"] = "CLIFF_RISK" if (abs(d_prev) > 450.0 or abs(d_next) > 450.0) else "SMOOTH_PLATEAU"
            sens_rows.append(row)
    write_csv(OUT_DIR / "03_stage10_1_threshold_sensitivity_with_freed_slots.csv", sens_rows)

    # =========================================================================
    # PART 3: CSCV PBO (S=12 CloseMonth blocks -> 924 splits, 35 cands, WITH FS)
    # =========================================================================
    print("[S10.1-03] Part 3: Computing CSCV PBO (S=12 -> 924 splits, 35 candidates, WITH Freed Slots) ...")
    catalog = s101_s02.build_strict_failclosed_catalog()
    cands = [c for c in catalog if c["TargetTier"] != "REF_BASELINE"]
    M = len(cands)
    assert M == 35

    cand_month_net: Dict[str, List[float]] = {}
    cand_month_stp: Dict[str, List[int]] = {}
    cand_month_r10k: Dict[str, List[int]] = {}
    for c in cands:
        cid = c["CandidateID"]
        fn = c["Fn"]
        mn = [0.0] * n_months
        ms = [0] * n_months
        mr10 = [0] * n_months
        for r in pool_all:
            if fn(features[r["SignalID"]]):
                mi = month_to_idx[r["CloseMonth"]]
                mn[mi] += r["FinalProfit"]
                if r["Stop"] == 1:
                    ms[mi] += 1
                    mr10[mi] += r["R36_GE10000"]
        cand_month_net[cid] = mn
        cand_month_stp[cid] = ms
        cand_month_r10k[cid] = mr10

    # Real Executed MT5 benchmark monthly vectors (CloseMonth)
    real_bench_monthly: Dict[str, Tuple[List[float], List[int], List[int]]] = {}
    for b_key, b_lbl in [
        ("S7_R0_CONTROL",   "REAL_MT5_R0"),
        ("S7_HC4",          "REAL_MT5_HC4"),
        ("S7_HC6_STEAM",    "REAL_MT5_HC6_STEAM"),
        ("S7_HB5",          "REAL_MT5_HB5"),
        ("S7_HB5_T01_SOFT", "REAL_MT5_SOFT"),
    ]:
        eset = set(build_exec_sids[b_key])
        mn = [0.0] * n_months; ms = [0] * n_months; ms4 = [0] * n_months
        for r in pool_all:
            if r["SignalID"] in eset:
                mi = month_to_idx[r["CloseMonth"]]
                mn[mi] += r["FinalProfit"]
                ms[mi] += r["Stop"]
                ms4[mi] += r["S4"]
        real_bench_monthly[b_lbl] = (mn, ms, ms4)

    # Also rule-union benchmark monthly vectors (for transparent comparison!)
    ref_specs = {c["CandidateID"]: c["Fn"] for c in catalog if c["TargetTier"] == "REF_BASELINE"}
    rule_bench_monthly: Dict[str, Tuple[List[float], List[int], List[int]]] = {}
    for r_key, b_lbl in [
        ("REF_R0_CONTROL",   "RULE_UNION_R0"),
        ("REF_HB5",          "RULE_UNION_HB5"),
        ("REF_HB5_T01_SOFT", "RULE_UNION_SOFT"),
    ]:
        fn = ref_specs[r_key]
        mn = [0.0] * n_months; ms = [0] * n_months; ms4 = [0] * n_months
        for r in pool_all:
            if fn(features[r["SignalID"]]):
                mi = month_to_idx[r["CloseMonth"]]
                mn[mi] += r["FinalProfit"]
                ms[mi] += r["Stop"]
                ms4[mi] += r["S4"]
        rule_bench_monthly[b_lbl] = (mn, ms, ms4)

    # CSCV over S=12 contiguous blocks
    S = 12
    blocks = []
    for k in range(S):
        lo = (k * n_months) // S
        hi = ((k + 1) * n_months) // S
        blocks.append(list(range(lo, hi)))
    cids = [c["CandidateID"] for c in cands]

    blk_sum = {cid: [sum(cand_month_net[cid][i] for i in blk) for blk in blocks] for cid in cids}
    blk_sq = {cid: [sum(cand_month_net[cid][i] ** 2 for i in blk) for blk in blocks] for cid in cids}
    blk_len = [len(blk) for blk in blocks]
    blk_pen = {
        cid: [sum(cand_month_net[cid][i] - 20.0 * cand_month_stp[cid][i] - 500.0 * cand_month_r10k[cid][i] for i in blk) for blk in blocks]
        for cid in cids
    }

    all_splits = list(itertools.combinations(range(S), S // 2))
    assert len(all_splits) == 924

    def run_cscv(metric_mode: str) -> dict:
        under_med = 0
        logits = []
        oos_ranks = []
        is_winners = Counter()
        for is_idx in all_splits:
            is_set = set(is_idx)
            oos_idx = [k for k in range(S) if k not in is_set]
            n_is = sum(blk_len[k] for k in is_idx)
            n_oos = sum(blk_len[k] for k in oos_idx)
            is_scores = []
            oos_scores = []
            for cid in cids:
                if metric_mode == "MonthlySharpe":
                    s1 = sum(blk_sum[cid][k] for k in is_idx)
                    q1 = sum(blk_sq[cid][k] for k in is_idx)
                    mu1 = s1 / n_is
                    var1 = max(1e-12, (q1 / n_is) - mu1 * mu1)
                    is_sc = mu1 / math.sqrt(var1)
                    s2 = sum(blk_sum[cid][k] for k in oos_idx)
                    q2 = sum(blk_sq[cid][k] for k in oos_idx)
                    mu2 = s2 / n_oos
                    var2 = max(1e-12, (q2 / n_oos) - mu2 * mu2)
                    oos_sc = mu2 / math.sqrt(var2)
                else:
                    is_sc = sum(blk_pen[cid][k] for k in is_idx)
                    oos_sc = sum(blk_pen[cid][k] for k in oos_idx)
                is_scores.append(is_sc)
                oos_scores.append(oos_sc)
            best_i = max(range(M), key=lambda i: is_scores[i])
            is_winners[cids[best_i]] += 1
            chosen_oos = oos_scores[best_i]
            less = sum(1 for x in oos_scores if x < chosen_oos)
            eq = sum(1 for x in oos_scores if x == chosen_oos)
            rel_rank = (less + 0.5 * eq) / M
            rel_rank_clamped = min(1.0 - 1.0 / (2.0 * M), max(1.0 / (2.0 * M), rel_rank))
            oos_ranks.append(rel_rank)
            logits.append(math.log(rel_rank_clamped / (1.0 - rel_rank_clamped)))
            if rel_rank < 0.5:
                under_med += 1
        oos_ranks.sort()
        logits.sort()
        return {
            "Metric": metric_mode,
            "NumCandidates": M, "Splits": len(all_splits),
            "PBO": round(under_med / len(all_splits), 4),
            "Median_OOS_RelRank": round(oos_ranks[len(oos_ranks) // 2], 4),
            "Median_Logit": round(logits[len(logits) // 2], 4),
            "Top_IS_Selected": is_winners.most_common(5),
        }

    cscv_sharpe = run_cscv("MonthlySharpe")
    cscv_pen = run_cscv("PenalizedNet")
    print(f"  CSCV PBO (WITH FS) MonthlySharpe = {cscv_sharpe['PBO']:.4f} | Top IS: {cscv_sharpe['Top_IS_Selected'][:3]}")
    print(f"  CSCV PBO (WITH FS) PenalizedNet  = {cscv_pen['PBO']:.4f} | Top IS: {cscv_pen['Top_IS_Selected'][:3]}")

    # =========================================================================
    # PART 4: MULTIPLE-TESTING ACROSS ALL 35 CANDIDATES (L=6m, B=5,000, WITH FS)
    #         Paired against REAL EXECUTED MT5 R0, HB5, SOFT (+ Rule-Union check!)
    # =========================================================================
    print("[S10.1-03] Part 4: Paired Circular Block Bootstrap & Multiple Testing (35 cands, L=6m, B=5,000) ...")
    B = 5000
    L_mt = 6
    rng = random.Random(20261215)
    n_blk = (n_months + L_mt - 1) // L_mt
    boot_weights = []
    for _ in range(B):
        w = [0] * n_months
        taken = 0
        for _ in range(n_blk):
            st = rng.randrange(n_months)
            for off in range(L_mt):
                if taken >= n_months:
                    break
                w[(st + off) % n_months] += 1
                taken += 1
        boot_weights.append(w)

    mt_rows = []
    mt_summary = {}

    bench_pairs = [
        ("REAL_MT5_R0",     real_bench_monthly["REAL_MT5_R0"][0]),
        ("REAL_MT5_HB5",    real_bench_monthly["REAL_MT5_HB5"][0]),
        ("REAL_MT5_SOFT",   real_bench_monthly["REAL_MT5_SOFT"][0]),
        ("RULE_UNION_R0",   rule_bench_monthly["RULE_UNION_R0"][0]),
        ("RULE_UNION_HB5",  rule_bench_monthly["RULE_UNION_HB5"][0]),
        ("RULE_UNION_SOFT", rule_bench_monthly["RULE_UNION_SOFT"][0]),
    ]

    for bench_lbl, b_vec in bench_pairs:
        obs_diffs = []
        obs_tstats = []
        diff_vecs = []
        for cid in cids:
            dv = [cand_month_net[cid][i] - b_vec[i] for i in range(n_months)]
            diff_vecs.append(dv)
            s = sum(dv)
            mu = s / n_months
            sd = math.sqrt(max(1e-12, sum((x - mu) ** 2 for x in dv) / (n_months - 1)))
            obs_diffs.append(s)
            obs_tstats.append(mu / (sd / math.sqrt(n_months)))

        centered_vecs = [[dv[i] - obs_diffs[idx] / n_months for i in range(n_months)] for idx, dv in enumerate(diff_vecs)]
        boot_sums = [[0.0] * B for _ in range(M)]
        max_t_null = [-1e9] * B

        for b_i, w in enumerate(boot_weights):
            mx_t = -1e9
            for idx in range(M):
                dv = diff_vecs[idx]
                cv = centered_vecs[idx]
                bs = 0.0
                cs = 0.0
                cq = 0.0
                for m_i in range(n_months):
                    wm = w[m_i]
                    if wm:
                        bs += wm * dv[m_i]
                        cm = cv[m_i]
                        cs += wm * cm
                        cq += wm * cm * cm
                boot_sums[idx][b_i] = bs
                cmu = cs / n_months
                cvar = max(1e-12, (cq / n_months) - cmu * cmu)
                ct = cmu / math.sqrt(cvar / n_months)
                if ct > mx_t:
                    mx_t = ct
            max_t_null[b_i] = mx_t

        raw_pvals = []
        ci_los = []
        ci_his = []
        prob_pos = []
        maxt_pvals = []
        for idx in range(M):
            arr = sorted(boot_sums[idx])
            ci_los.append(arr[int(0.025 * B)])
            ci_his.append(arr[int(0.975 * B)])
            prob_pos.append(sum(1 for x in arr if x > 0.0) / B)
            p_raw = (1.0 + sum(1 for x in arr if x <= 0.0)) / (B + 1.0)
            raw_pvals.append(p_raw)
            p_mt = (1.0 + sum(1 for t0 in max_t_null if t0 >= obs_tstats[idx])) / (B + 1.0)
            maxt_pvals.append(p_mt)

        q_bh = bh_fdr(raw_pvals)
        p_holm = holm_bonf(raw_pvals)

        for idx, cid in enumerate(cids):
            verdict = evidence_label(obs_diffs[idx], ci_los[idx], raw_pvals[idx], q_bh[idx], maxt_pvals[idx])
            mt_rows.append({
                "Benchmark": bench_lbl,
                "CandidateID": cid,
                "Obs_DeltaNet_USD": round(obs_diffs[idx], 2),
                "Boot_CI95_Lo_L6": round(ci_los[idx], 2),
                "Boot_CI95_Hi_L6": round(ci_his[idx], 2),
                "Prob_DeltaNet_GT0": round(prob_pos[idx], 4),
                "Raw_OneSided_p": round(raw_pvals[idx], 5),
                "BH_FDR_q_35cands": round(q_bh[idx], 5),
                "Holm_FWER_p_35cands": round(p_holm[idx], 5),
                "White_MaxT_FWER_p_35cands": round(maxt_pvals[idx], 5),
                "EvidenceVerdict": verdict,
            })

        mt_summary[bench_lbl] = {
            "Cands_Raw_p_lt_0p05": sum(1 for p in raw_pvals if p < 0.05),
            "Cands_BH_FDR_q_lt_0p05": sum(1 for q in q_bh if q < 0.05),
            "Cands_BH_FDR_q_lt_0p10": sum(1 for q in q_bh if q < 0.10),
            "Cands_Holm_lt_0p05": sum(1 for p in p_holm if p < 0.05),
            "Cands_WhiteMaxT_lt_0p05": sum(1 for p in maxt_pvals if p < 0.05),
        }

    write_csv(OUT_DIR / "03_stage10_1_cscv_pbo_and_multiple_testing_with_freed_slots.csv", mt_rows)

    print("\n=== STAGE 10.1 MULTIPLE-TESTING VERDICT ON TOP 5 (WITH FREED SLOTS, L=6m, B=5,000) ===")
    mt_idx = {(r["Benchmark"], r["CandidateID"]): r for r in mt_rows}
    for cid in s101_s02.TOP5_IDS:
        r0 = mt_idx[("REAL_MT5_R0", cid)]
        hb = mt_idx[("REAL_MT5_HB5", cid)]
        sf = mt_idx[("REAL_MT5_SOFT", cid)]
        print(f"  {cid[:12]} | vs REAL_R0: {r0['Obs_DeltaNet_USD']:+7.1f} [{r0['Boot_CI95_Lo_L6']:+6.0f},{r0['Boot_CI95_Hi_L6']:+6.0f}] q={r0['BH_FDR_q_35cands']:.4f} maxT={r0['White_MaxT_FWER_p_35cands']:.4f} ({r0['EvidenceVerdict']})")
        print(f"               | vs REAL_HB5:{hb['Obs_DeltaNet_USD']:+7.1f} [{hb['Boot_CI95_Lo_L6']:+6.0f},{hb['Boot_CI95_Hi_L6']:+6.0f}] p={hb['Raw_OneSided_p']:.4f} q={hb['BH_FDR_q_35cands']:.4f} ({hb['EvidenceVerdict']})")
        print(f"               | vs REAL_SFT:{sf['Obs_DeltaNet_USD']:+7.1f} [{sf['Boot_CI95_Lo_L6']:+6.0f},{sf['Boot_CI95_Hi_L6']:+6.0f}] p={sf['Raw_OneSided_p']:.4f} q={sf['BH_FDR_q_35cands']:.4f} ({sf['EvidenceVerdict']})")

    # =========================================================================
    # PART 5: DETAILED PAIRED BLOCK BOOTSTRAP (L=3, 6, 12m x 5,000) FOR TOP 5
    # =========================================================================
    print("\n[S10.1-03] Part 5: Detailed Paired Block Bootstrap (L=3, 6, 12m x 5,000) for Top 5 vs Real MT5 Benchmarks ...")
    cat_map = {c["CandidateID"]: c["Fn"] for c in catalog}

    def monthly_triplet_cand(cid: str) -> Tuple[List[float], List[int], List[int]]:
        fn = cat_map[cid]
        mn = [0.0] * n_months; ms = [0] * n_months; ms4 = [0] * n_months
        for r in pool_all:
            if fn(features[r["SignalID"]]):
                mi = month_to_idx[r["CloseMonth"]]
                mn[mi] += r["FinalProfit"]
                ms[mi] += r["Stop"]
                ms4[mi] += r["S4"]
        return mn, ms, ms4

    cand_trips = {cid: monthly_triplet_cand(cid) for cid in s101_s02.TOP5_IDS}
    boot_rows = []
    for L in (3, 6, 12):
        rng_l = random.Random(20261215 + L * 101)
        nb = (n_months + L - 1) // L
        ws = []
        for _ in range(B):
            w = [0] * n_months
            t = 0
            for _ in range(nb):
                st = rng_l.randrange(n_months)
                for off in range(L):
                    if t >= n_months:
                        break
                    w[(st + off) % n_months] += 1
                    t += 1
            ws.append(w)

        for cid in s101_s02.TOP5_IDS:
            cn, cs, cs4 = cand_trips[cid]
            for b_lbl in ("REAL_MT5_R0", "REAL_MT5_HC4", "REAL_MT5_HC6_STEAM", "REAL_MT5_HB5", "REAL_MT5_SOFT"):
                bn, bs, bs4 = real_bench_monthly[b_lbl]
                dn = [cn[i] - bn[i] for i in range(n_months)]
                ds = [cs[i] - bs[i] for i in range(n_months)]
                ds4 = [cs4[i] - bs4[i] for i in range(n_months)]
                obs_dn, obs_ds, obs_ds4 = sum(dn), sum(ds), sum(ds4)

                bdn, bds, bds4 = [], [], []
                for w in ws:
                    sn = ss = s4 = 0.0
                    for m_i in range(n_months):
                        wm = w[m_i]
                        if wm:
                            sn += wm * dn[m_i]
                            ss += wm * ds[m_i]
                            s4 += wm * ds4[m_i]
                    bdn.append(sn); bds.append(ss); bds4.append(s4)
                bdn.sort(); bds.sort(); bds4.sort()
                boot_rows.append({
                    "BlockMonths_L": L, "Draws_B": B,
                    "CandidateID": cid, "RealMT5_Benchmark": b_lbl,
                    "Obs_DeltaNet_USD": round(obs_dn, 2),
                    "DeltaNet_CI95_Lo": round(bdn[int(0.025 * B)], 2),
                    "DeltaNet_CI95_Hi": round(bdn[int(0.975 * B)], 2),
                    "Prob_DeltaNet_GT0": round(sum(1 for x in bdn if x > 0) / B, 4),
                    "Obs_DeltaStops": obs_ds,
                    "DeltaStops_CI95_Lo": round(bds[int(0.025 * B)], 1),
                    "DeltaStops_CI95_Hi": round(bds[int(0.975 * B)], 1),
                    "Prob_DeltaStops_LT0": round(sum(1 for x in bds if x < 0) / B, 4),
                    "Obs_DeltaS4": obs_ds4,
                    "DeltaS4_CI95_Lo": round(bds4[int(0.025 * B)], 1),
                    "DeltaS4_CI95_Hi": round(bds4[int(0.975 * B)], 1),
                })

    write_csv(OUT_DIR / "03_stage10_1_paired_block_bootstrap_with_freed_slots.csv", boot_rows)

    ov_summary = {
        "Disclosure": "2014-2026 history is NOT an untouched Holdout; subset evaluation WITH Freed Slots is NOT a real MT5 backtest; R36 is NOT a full account-level margin simulation.",
        "CSCV_PBO_MonthlySharpe_WithFS": cscv_sharpe,
        "CSCV_PBO_PenalizedNet_WithFS": cscv_pen,
        "MultipleTesting_Counts_WithFS": mt_summary,
    }
    (OUT_DIR / "03_stage10_1_overfitting_summary.json").write_text(json.dumps(ov_summary, indent=2), encoding="utf-8")
    print("[S10.1-03] DONE. All Stage 10.1 corrected statistical artifacts written.")


if __name__ == "__main__":
    main()
