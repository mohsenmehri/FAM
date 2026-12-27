#!/usr/bin/env python3
"""
Stage 10 — Script 04: Anti-Overfitting Validation Suite (Tasks 9 & 10)
======================================================================
1. Nested Expanding Walk-Forward Validation (9 outer unseen years: 2018-2026)
2. Threshold Sensitivity & Plateau Smoothness Audit (all key numeric cutoffs)
3. CSCV Probability of Backtest Overfitting (PBO, S=12 blocks -> C(12,6)=924 exact splits)
4. Multiple-Testing Control across all 35 candidates:
     - Paired Circular Block Bootstrap p-values (5,000 draws, L=6 months)
     - Benjamini-Hochberg FDR (q)
     - Holm-Bonferroni FWER (p_holm)
     - White's Reality Check / Romano-Wolf Max-T FWER (p_maxT)
5. Paired Circular Moving-Block Bootstrap (L=3, 6, 12 months, 5,000 draws) for shortlisted candidates
   vs R0_CONTROL, HB5, HC4, HC6_STEAM, and HB5_T01_SOFT
6. Final Top-5 Candidate Selection Table for Future Real MT5 Backtesting

EXPLICIT SCIENTIFIC DISCLOSURE:
  Prior 2014-2026 XAUUSD M1 history was inspected in Stages 1-9 and is NOT an untouched Holdout.
  All subset results are historical observed-subset diagnostics, NOT real MT5 backtests.
  R36 is a single-setup modeled gross path, NOT a full account-level margin simulation.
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
OUT_DIR = REPO_ROOT / "FAM_Stage10_Advanced_Adaptive_Filter_Discovery" / "results"
CACHE_PATH = Path("/tmp/stage10_master_cache.json.gz")

# Reuse candidate catalog & building blocks directly from Script 03
S03_PATH = REPO_ROOT / "FAM_Stage10_Advanced_Adaptive_Filter_Discovery" / "scripts" / "03_stage10_candidate_design_and_multicriteria_ranking.py"
_spec = importlib.util.spec_from_file_location("s10_s03", S03_PATH)
s03 = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(s03)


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
    return {
        "N": n,
        "Wins": wins,
        "Wins_PctR0": 100.0 * wins / 1914.0,
        "Stops": stops,
        "StopPct": (100.0 * stops / n) if n else None,
        "S4Pct": (100.0 * s4 / n) if n else None,
        "S5Pct": (100.0 * s5 / n) if n else None,
        "Net": net,
        "PF": (gp / gl) if gl > 0 else None,
        "R36_GE900": r900,
        "R36_GE10000": r10k,
        "Worst_R36": worst_r36,
    }


def make_months_list() -> List[str]:
    out = []
    for y in range(2014, 2027):
        max_m = 8 if y == 2026 else 12
        for m in range(1, max_m + 1):
            out.append(f"{y:04d}-{m:02d}")
    return out


def main() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    print("[04] Loading cached master dataset ...")
    with gzip.open(CACHE_PATH, "rt", encoding="utf-8") as gz:
        cache = json.load(gz)
    features = {int(k): v for k, v in cache["features"].items()}
    observed = {int(k): v for k, v in cache["observed"].items()}

    # Clean two-band observed pool (excludes the 8 concurrency-only original-band Freed Slots so comparisons stay apples-to-apples)
    pool_core = [
        r for r in observed.values()
        if r["Complete"] == 1 and r["Cohort"] != "FREED_SLOT_FROM_R0_BYPASS"
    ]
    pool_by_year: Dict[int, List[dict]] = defaultdict(list)
    for r in pool_core:
        pool_by_year[r["Year"]].append(r)

    months = make_months_list()
    month_to_idx = {m: i for i, m in enumerate(months)}
    n_months = len(months)
    assert n_months == 152

    # =========================================================================
    # PART 1: NESTED EXPANDING WALK-FORWARD VALIDATION (9 Outer Years: 2018-2026)
    # =========================================================================
    print("[04] Part 1: Running Nested Expanding Walk-Forward Validation (9 outer years: 2018-2026)...")

    def build_family_grids() -> Dict[str, List[Tuple[str, Callable[[dict], bool]]]]:
        grids: Dict[str, List[Tuple[str, Callable[[dict], bool]]]] = {}

        # Family 1 (Tier 1/2 Freed-Slot-Safe ~75%): Orig = HC4P_M30 & NOT SteamP; tune RelaxBand (ema, gann)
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

        # Family 2 (Tier 2/3 High-Efficiency ~84-90%): Orig = HC4P_M30; tune RelaxBand (ema, gann)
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

        # Family 3 (Tier 3 EMA+M5E200 ~90%): Orig = HC4P_M30; tune RelaxBand (ema, m5_e200)
        g3 = []
        for ema_l in (19, 20, 21):
            for m5_l in (2.5, 3.0, 3.5, 4.0):
                lbl = f"Orig=HC4PM30|Rel=EMA<={ema_l}&M5E200<={m5_l}"
                def mk3(el=ema_l, ml=m5_l):
                    return lambda f: s03.valid_s7(f) and s03.dbps_le(f, 26.0) and (
                        (s03.is_orig_band(f) and (s03.hc1_core(f) or s03.exh_ema(f, 20) or s03.mild_slp_30_ema(f, 20)))
                        or (s03.is_relax_band(f, -0.80) and s03.hb_core(f) and f["S7_EMAs_Ag24"] <= el and f["M5_AgainstEMA200_ATR"] is not None and f["M5_AgainstEMA200_ATR"] <= ml)
                    )
                g3.append((lbl, mk3()))
        grids["Fam3_HC4PM30_M5E200_90pct"] = g3

        # Family 4 (Tier 4 >100% Expansion): Orig = (HB5|Mild30_EMA20) & NOT(M15>30 & FS); tune RelaxBand Steamroller guard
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

    # Pre-compute R0 and SOFT benchmarks on the exact 2018-2026 outer OOS window
    oos_pool = [r for y in outer_years for r in pool_by_year[y]]
    for ref_name, ref_fn in [
        ("BENCH_R0_CONTROL_2018_2026", lambda f: f["S7_WouldPass_R0"] == 1),
        ("BENCH_HC4_2018_2026", lambda f: f["S7_WouldPass_HC4"] == 1),
        ("BENCH_HC6_STEAM_2018_2026", lambda f: f["S7_WouldPass_HC6_STEAM"] == 1),
        ("BENCH_HB5_2018_2026", lambda f: f["S7_WouldPass_HB5"] == 1),
        ("BENCH_HB5_T01_SOFT_2018_2026", lambda f: f["S7_WouldPass_HB5_T01_SOFT"] == 1),
    ]:
        sub = [r for r in oos_pool if ref_fn(features[r["SignalID"]])]
        qm = quick_metrics(sub)
        nwf_summary_rows.append({
            "FamilyOrBench": ref_name,
            "Type": "FIXED_BENCHMARK_OOS_WINDOW",
            "OuterFolds": len(outer_years),
            "OOS_N": qm["N"],
            "OOS_Wins": qm["Wins"],
            "OOS_Stops": qm["Stops"],
            "OOS_StopPct": qm["StopPct"],
            "OOS_S4Pct": qm["S4Pct"],
            "OOS_S5Pct": qm["S5Pct"],
            "OOS_Net_USD": qm["Net"],
            "OOS_PF": qm["PF"],
            "OOS_R36_GE900": qm["R36_GE900"],
            "OOS_R36_GE10000": qm["R36_GE10000"],
            "OOS_PositiveFolds": sum(1 for y in outer_years if sum(r["FinalProfit"] for r in pool_by_year[y] if ref_fn(features[r["SignalID"]])) > 0),
            "Modal_InnerParam": "FIXED",
            "InnerParam_ModalFreq": "9/9",
            "InSample_BestFixed_OOSNet": qm["Net"],
            "NestedOOS_vs_OracleFixed_Ratio": 1.0,
        })

    for fam_name, grid in fam_grids.items():
        # Pre-evaluate every grid config by year for speed
        pass_by_cfg_year = {}
        for lbl, fn in grid:
            pass_by_cfg_year[lbl] = {
                y: [r for r in pool_by_year[y] if fn(features[r["SignalID"]])]
                for y in range(2014, 2027)
            }

        oos_trades_all = []
        chosen_labels = []
        pos_folds = 0
        for test_y in outer_years:
            # Inner selection strictly on Year < test_y (ZERO leakage!)
            best_lbl = None
            best_obj = -1e18
            for lbl, _ in grid:
                tr = [r for y in range(2014, test_y) for r in pass_by_cfg_year[lbl][y]]
                qm_tr = quick_metrics(tr)
                # Penalized risk-adjusted objective (net minus tail & stop penalties)
                obj = qm_tr["Net"] - 500.0 * qm_tr["R36_GE10000"] - 40.0 * qm_tr["R36_GE900"] - 20.0 * qm_tr["Stops"]
                if obj > best_obj:
                    best_obj = obj
                    best_lbl = lbl
            chosen_labels.append(best_lbl)
            te = pass_by_cfg_year[best_lbl][test_y]
            oos_trades_all.extend(te)
            qm_te = quick_metrics(te)
            if qm_te["Net"] > 0:
                pos_folds += 1
            nwf_fold_rows.append({
                "Family": fam_name,
                "TestYear": test_y,
                "TrainYears": f"2014..{test_y-1}",
                "ChosenInnerConfig": best_lbl,
                "InnerObjective": best_obj,
                "OOS_N": qm_te["N"],
                "OOS_Wins": qm_te["Wins"],
                "OOS_Stops": qm_te["Stops"],
                "OOS_Net_USD": qm_te["Net"],
                "OOS_PF": qm_te["PF"],
                "OOS_R36_GE900": qm_te["R36_GE900"],
                "OOS_R36_GE10000": qm_te["R36_GE10000"],
            })

        qm_oos = quick_metrics(oos_trades_all)
        modal_lbl, modal_cnt = Counter(chosen_labels).most_common(1)[0]
        # Oracle best fixed config over 2018-2026 (to measure Nested OOS retention / degradation honestly)
        oracle_net = max(
            quick_metrics([r for y in outer_years for r in pass_by_cfg_year[lbl][y]])["Net"]
            for lbl, _ in grid
        )
        nwf_summary_rows.append({
            "FamilyOrBench": fam_name,
            "Type": "NESTED_WALK_FORWARD_OOS",
            "OuterFolds": len(outer_years),
            "OOS_N": qm_oos["N"],
            "OOS_Wins": qm_oos["Wins"],
            "OOS_Stops": qm_oos["Stops"],
            "OOS_StopPct": qm_oos["StopPct"],
            "OOS_S4Pct": qm_oos["S4Pct"],
            "OOS_S5Pct": qm_oos["S5Pct"],
            "OOS_Net_USD": qm_oos["Net"],
            "OOS_PF": qm_oos["PF"],
            "OOS_R36_GE900": qm_oos["R36_GE900"],
            "OOS_R36_GE10000": qm_oos["R36_GE10000"],
            "OOS_PositiveFolds": pos_folds,
            "Modal_InnerParam": modal_lbl,
            "InnerParam_ModalFreq": f"{modal_cnt}/{len(outer_years)}",
            "InSample_BestFixed_OOSNet": oracle_net,
            "NestedOOS_vs_OracleFixed_Ratio": (qm_oos["Net"] / oracle_net) if oracle_net > 0 else None,
        })

    write_csv(OUT_DIR / "04_nested_walk_forward_results.csv", nwf_summary_rows)
    write_csv(OUT_DIR / "04_nested_wf_fold_details.csv", nwf_fold_rows)

    # =========================================================================
    # PART 2: THRESHOLD SENSITIVITY & PLATEAU SMOOTHNESS AUDIT
    # =========================================================================
    print("[04] Part 2: Running Threshold Sensitivity & Plateau Audit ...")
    sens_rows = []

    def sweep(sweep_name: str, param_name: str, values: list, mk_fn: Callable) -> None:
        nets = []
        stps = []
        buf = []
        for v in values:
            fn = mk_fn(v)
            sub = [r for r in pool_core if fn(features[r["SignalID"]])]
            qm = quick_metrics(sub)
            early_n = sum(r["FinalProfit"] for r in sub if r["Year"] <= 2020)
            late_n = sum(r["FinalProfit"] for r in sub if r["Year"] >= 2021)
            row = {
                "SweepName": sweep_name,
                "ParamName": param_name,
                "ParamValue": v,
                **qm,
                "Early14_20_Net": early_n,
                "Late21_26_Net": late_n,
            }
            buf.append(row)
            nets.append(qm["Net"])
            stps.append(qm["Stops"])
        # Compute local neighbor cliff delta for each interior point
        for i, row in enumerate(buf):
            nbrs = [nets[j] for j in (i - 1, i + 1) if 0 <= j < len(buf)]
            row["MaxNeighborNetJump_USD"] = max(abs(row["Net"] - nb) for nb in nbrs) if nbrs else 0.0
            row["PlateauFlag"] = "CLIFF_RISK" if row["MaxNeighborNetJump_USD"] > 450.0 else "SMOOTH_PLATEAU"
            sens_rows.append(row)

    # Sweep 1: RelaxBand EMA24 limit (inside T90_C2: HC4P_M30 + Soft EMA<=k & Gann>=1)
    sweep("S1_T90_RelaxBand_EMA24_Lim", "EMA24_Max", [16, 17, 18, 19, 20, 21, 22, 23, 24],
          lambda k: lambda f: s03.valid_s7(f) and s03.dbps_le(f, 26.0) and (
              (s03.is_orig_band(f) and (s03.hc1_core(f) or s03.exh_ema(f, 20) or s03.mild_slp_30_ema(f, 20)))
              or (s03.is_relax_band(f, -0.80) and s03.hb_core(f) and f["S7_EMAs_Ag24"] <= k and f["S7_Gann_HTF4_Aligned"] >= 1)
          ))
    # Sweep 2: RelaxBand Gann_HTF4 min (inside HC4P_M30 + Soft EMA<=20 & Gann>=g)
    sweep("S2_T80_T90_RelaxBand_Gann4_Min", "Gann_HTF4_Min", [0, 1, 2, 3, 4],
          lambda g: lambda f: s03.valid_s7(f) and s03.dbps_le(f, 26.0) and (
              (s03.is_orig_band(f) and (s03.hc1_core(f) or s03.exh_ema(f, 20) or s03.mild_slp_30_ema(f, 20)))
              or (s03.is_relax_band(f, -0.80) and s03.hb_core(f) and f["S7_EMAs_Ag24"] <= 20 and f["S7_Gann_HTF4_Aligned"] >= g)
          ))
    # Sweep 3: RelaxBand T01 soft cutoff (-1.3185 -> -0.80)
    sweep("S3_T90_RelaxBand_T01_Cutoff", "T01_Soft_Max", [-1.3185, -1.20, -1.10, -1.00, -0.90, -0.80],
          lambda t: lambda f: s03.valid_s7(f) and s03.dbps_le(f, 26.0) and (
              (s03.is_orig_band(f) and (s03.hc1_core(f) or s03.exh_ema(f, 20) or s03.mild_slp_30_ema(f, 20)))
              or (s03.is_relax_band(f, t) and s03.hb_core(f) and f["S7_EMAs_Ag24"] <= 20 and f["S7_Gann_HTF4_Aligned"] >= 1)
          ))
    # Sweep 4: Tier 4 Full-Stack Steamroller EMA24 floor (inside T100_D2)
    sweep("S4_T100_FullStack_EMA24_Floor", "FS_EMA24_Min", [19, 20, 21, 22, 23, 24],
          lambda fe: lambda f: s03.valid_s7(f) and s03.dbps_le(f, 26.0) and (
              (s03.is_orig_band(f) and (s03.hc1_core(f) or s03.exh_ema(f, 20) or s03.mild_slp_30_ema(f, 20)))
              or (s03.is_relax_band(f, -0.80) and s03.hb_core(f) and not (f["S7_EMAs_Ag24"] >= fe and f["S7_HTF_PriceAgEMA200"] == 4 and f["S7_Gann_HTF4_Aligned"] == 0))
          ))
    # Sweep 5: M5_AgainstEMA200_ATR limit (testing whether T100_D8's 5.0 cutoff is plateau or cliff!)
    sweep("S5_T100_D8_M5_AgainstEMA200_Lim", "M5_AgEMA200_Max", [2.5, 3.0, 3.5, 4.0, 4.5, 5.0, 6.0, 7.5, 9.0, 99.0],
          lambda ml: lambda f: s03.valid_s7(f) and s03.dbps_le(f, 26.0) and (
              (s03.is_orig_band(f) and (s03.hb_core(f) or s03.mild_slp_30_ema(f, 20)) and not (f["S4_M15_ADX_AgainstOnly"] > 30.0 and s03.veto_fullstack(f)))
              or (s03.is_relax_band(f, -0.80) and s03.hb_core(f) and not (f["S7_EMAs_Ag24"] >= 22 and (f["S7_Gann_HTF4_Aligned"] == 0 or (f["M5_AgainstEMA200_ATR"] is not None and f["M5_AgainstEMA200_ATR"] > ml))))
          ))
    # Sweep 6: OrigBand ExhEMA limit (18..22) inside T90_C2
    sweep("S6_OrigBand_ExhEMA_Lim", "Orig_ExhEMA_Max", [18, 19, 20, 21, 22, 23, 24],
          lambda el: lambda f: s03.valid_s7(f) and s03.dbps_le(f, 26.0) and (
              (s03.is_orig_band(f) and (s03.hc1_core(f) or s03.exh_ema(f, el) or s03.mild_slp_30_ema(f, el)))
              or (s03.is_relax_band(f, -0.80) and s03.hb_core(f) and f["S7_EMAs_Ag24"] <= 20 and f["S7_Gann_HTF4_Aligned"] >= 1)
          ))
    # Sweep 7: D_bps cap (20..30) inside T90_C2
    sweep("S7_T90_DBps_Cap", "D_bps_Max", [20.0, 22.0, 24.0, 26.0, 28.0, 30.0],
          lambda dlim: lambda f: s03.valid_s7(f) and s03.dbps_le(f, dlim) and (
              (s03.is_orig_band(f) and (s03.hc1_core(f) or s03.exh_ema(f, 20) or s03.mild_slp_30_ema(f, 20)))
              or (s03.is_relax_band(f, -0.80) and s03.hb_core(f) and f["S7_EMAs_Ag24"] <= 20 and f["S7_Gann_HTF4_Aligned"] >= 1)
          ))
    # Sweep 8: OrigBand MildSlp M30_Slope cap (0.5..1.6) inside T90_C2
    sweep("S8_OrigBand_MildSlp_M30Cap", "M30_Slope_Max", [0.50, 0.80, 1.00, 1.20, 1.40, 1.60],
          lambda sl: lambda f: s03.valid_s7(f) and s03.dbps_le(f, 26.0) and (
              (s03.is_orig_band(f) and (s03.hc1_core(f) or s03.exh_ema(f, 20) or (f["S4_M15_ADX_AgainstOnly"] <= 30.0 and f["S4_M30_ADXSlope5"] <= sl and f["S7_EMAs_Ag24"] <= 20)))
              or (s03.is_relax_band(f, -0.80) and s03.hb_core(f) and f["S7_EMAs_Ag24"] <= 20 and f["S7_Gann_HTF4_Aligned"] >= 1)
          ))

    write_csv(OUT_DIR / "04_threshold_sensitivity_plateaus.csv", sens_rows)

    # =========================================================================
    # PART 3: CSCV PBO (S=12 BLOCKS -> 924 EXACT SPLITS) + MULTIPLE-TESTING CONTROL
    # =========================================================================
    print("[04] Part 3: Computing CSCV PBO (924 exact splits) & Multiple-Testing Corrections (BH-FDR / Holm / Max-T)...")
    catalog = s03.build_candidate_catalog()
    non_ref_specs = [c for c in catalog if c["TargetTier"] != "REF_BASELINE"]
    ref_specs = {c["CandidateID"]: c for c in catalog if c["TargetTier"] == "REF_BASELINE"}

    # Build monthly metric vectors (length 152) for all 41 specs (6 refs + 35 candidates)
    monthly_net: Dict[str, List[float]] = {}
    monthly_wins: Dict[str, List[int]] = {}
    monthly_stops: Dict[str, List[int]] = {}
    monthly_s4: Dict[str, List[int]] = {}
    monthly_s5: Dict[str, List[int]] = {}
    monthly_r10k: Dict[str, List[int]] = {}

    for spec in catalog:
        cid = spec["CandidateID"]
        fn = spec["Fn"]
        vn = [0.0] * n_months
        vw = [0] * n_months
        vs = [0] * n_months
        v4 = [0] * n_months
        v5 = [0] * n_months
        v10 = [0] * n_months
        for r in pool_core:
            if fn(features[r["SignalID"]]):
                mi = month_to_idx[r["Month"]]
                vn[mi] += r["FinalProfit"]
                vw[mi] += r["Win"]
                vs[mi] += r["Stop"]
                v4[mi] += r["S4"]
                v5[mi] += r["S5"]
                v10[mi] += (r["R36_GE10000"] if r["Stop"] == 1 else 0)
        monthly_net[cid] = vn
        monthly_wins[cid] = vw
        monthly_stops[cid] = vs
        monthly_s4[cid] = v4
        monthly_s5[cid] = v5
        monthly_r10k[cid] = v10

    # CSCV with S=12 chronological blocks (first 144 months = 12 blocks x 12 months, plus last 8 months appended to block 12 or 12 balanced ~12-13m blocks)
    # Partition 152 months into 12 contiguous blocks of sizes [13,13,13,13,13,13,13,13,12,12,12,12] (sum = 152!)
    block_sizes = [13] * 8 + [12] * 4
    assert sum(block_sizes) == n_months
    blocks: List[List[int]] = []
    cur = 0
    for bs in block_sizes:
        blocks.append(list(range(cur, cur + bs)))
        cur += bs

    # Pre-aggregate per-block monthly Net, sum-of-squares, and Stops for all 35 candidates
    cids_35 = [s["CandidateID"] for s in non_ref_specs]
    blk_sum = {cid: [sum(monthly_net[cid][i] for i in blk) for blk in blocks] for cid in cids_35}
    blk_sq = {cid: [sum(monthly_net[cid][i] ** 2 for i in blk) for blk in blocks] for cid in cids_35}
    blk_stp = {cid: [sum(monthly_stops[cid][i] for i in blk) for blk in blocks] for cid in cids_35}
    blk_len = [len(blk) for blk in blocks]

    def calc_sharpe_from_blocks(cid: str, b_idxs: Tuple[int, ...]) -> float:
        m_cnt = sum(blk_len[b] for b in b_idxs)
        s1 = sum(blk_sum[cid][b] for b in b_idxs)
        s2 = sum(blk_sq[cid][b] for b in b_idxs)
        mu = s1 / m_cnt
        var = max(1e-12, (s2 / m_cnt) - mu * mu)
        return mu / math.sqrt(var)

    def calc_pennet_from_blocks(cid: str, b_idxs: Tuple[int, ...]) -> float:
        return sum(blk_sum[cid][b] - 25.0 * blk_stp[cid][b] for b in b_idxs)

    all_splits = list(itertools.combinations(range(12), 6))
    assert len(all_splits) == 924

    pbo_sharpe_overfit = 0
    pbo_pennet_overfit = 0
    oos_rel_ranks_sharpe = []
    oos_rel_ranks_pennet = []
    is_best_sharpe_counts = Counter()
    is_best_pennet_counts = Counter()

    for is_blks in all_splits:
        is_set = set(is_blks)
        oos_blks = tuple(b for b in range(12) if b not in is_set)
        # Sharpe metric
        is_scores = [(calc_sharpe_from_blocks(cid, is_blks), cid) for cid in cids_35]
        oos_scores = {cid: calc_sharpe_from_blocks(cid, oos_blks) for cid in cids_35}
        best_cid = max(is_scores)[1]
        is_best_sharpe_counts[best_cid] += 1
        oos_sorted = sorted(oos_scores.values())
        # Relative rank of best_cid in OOS (0=worst, 1=best)
        better_cnt = sum(1 for v in oos_sorted if v < oos_scores[best_cid])
        rel_rank = (better_cnt + 0.5) / len(cids_35)
        oos_rel_ranks_sharpe.append(rel_rank)
        if rel_rank < 0.5:
            pbo_sharpe_overfit += 1

        # Penalized Net metric
        is_pn = [(calc_pennet_from_blocks(cid, is_blks), cid) for cid in cids_35]
        oos_pn = {cid: calc_pennet_from_blocks(cid, oos_blks) for cid in cids_35}
        best_pn_cid = max(is_pn)[1]
        is_best_pennet_counts[best_pn_cid] += 1
        better_pn = sum(1 for v in oos_pn.values() if v < oos_pn[best_pn_cid])
        rel_rank_pn = (better_pn + 0.5) / len(cids_35)
        oos_rel_ranks_pennet.append(rel_rank_pn)
        if rel_rank_pn < 0.5:
            pbo_pennet_overfit += 1

    pbo_sharpe = pbo_sharpe_overfit / len(all_splits)
    pbo_pennet = pbo_pennet_overfit / len(all_splits)

    # Multiple-Testing Control across all 35 candidates via paired circular block bootstrap (L=6m, B=5,000)
    B = 5000
    L = 6
    rng = random.Random(20261215)
    n_blks_draw = math.ceil(n_months / L)
    # Pre-generate exact circular block indices (B x 152) shared across ALL 35 candidates for exact Max-T FWER!
    boot_indices: List[List[int]] = []
    for _ in range(B):
        idx = []
        for _k in range(n_blks_draw):
            st = rng.randrange(n_months)
            for j in range(L):
                idx.append((st + j) % n_months)
        boot_indices.append(idx[:n_months])

    def run_multi_test_vs_ref(ref_cid: str) -> List[dict]:
        ref_v = monthly_net[ref_cid]
        obs_deltas = {}
        centered_vecs = {}
        std_vecs = {}
        obs_tstats = {}
        for cid in cids_35:
            d = [monthly_net[cid][i] - ref_v[i] for i in range(n_months)]
            mu = sum(d) / n_months
            obs_deltas[cid] = sum(d)
            var = sum((x - mu) ** 2 for x in d) / max(1, n_months - 1)
            sd = math.sqrt(var) if var > 1e-12 else 1.0
            std_vecs[cid] = sd
            centered_vecs[cid] = [x - mu for x in d]
            obs_tstats[cid] = (mu / (sd / math.sqrt(n_months))) if var > 1e-12 else 0.0

        # Compute null bootstrap distribution under H0: E[delta] = 0 (centered!) for individual p and Max-T FWER
        indiv_ge = Counter()
        max_t_null = []
        for b_i in range(B):
            idxs = boot_indices[b_i]
            m_t = -1e18
            for cid in cids_35:
                cv = centered_vecs[cid]
                s_null = sum(cv[i] for i in idxs)
                t_null = (s_null / n_months) / (std_vecs[cid] / math.sqrt(n_months))
                if t_null >= obs_tstats[cid]:
                    indiv_ge[cid] += 1
                if t_null > m_t:
                    m_t = t_null
            max_t_null.append(m_t)

        max_t_null.sort()
        raw_p = [(indiv_ge[cid] + 1.0) / (B + 1.0) for cid in cids_35]
        q_bh = bh_fdr(raw_p)
        p_holm = holm_bonf(raw_p)

        out = []
        for cid, rp, qb, ph in zip(cids_35, raw_p, q_bh, p_holm):
            # White's Reality Check / Max-T FWER p-value
            ge_maxt = sum(1 for v in max_t_null if v >= obs_tstats[cid])
            p_maxt = (ge_maxt + 1.0) / (B + 1.0)
            out.append({
                "Reference": ref_cid,
                "CandidateID": cid,
                "Observed_NetDelta_USD": obs_deltas[cid],
                "Observed_StopDelta": sum(monthly_stops[cid]) - sum(monthly_stops[ref_cid]),
                "Observed_WinDelta": sum(monthly_wins[cid]) - sum(monthly_wins[ref_cid]),
                "Observed_tStat": obs_tstats[cid],
                "Boot_OneSided_p_Raw": rp,
                "BH_FDR_q_35cands": qb,
                "Holm_FWER_p_35cands": ph,
                "White_MaxT_FWER_p_35cands": p_maxt,
            })
        return out

    mt_rows = (
        run_multi_test_vs_ref("REF_R0_CONTROL")
        + run_multi_test_vs_ref("REF_HB5")
        + run_multi_test_vs_ref("REF_HB5_T01_SOFT")
    )
    write_csv(OUT_DIR / "04_overfitting_cscv_pbo_and_multiple_testing.csv", mt_rows)

    overfit_summary = {
        "explicit_holdout_disclosure": (
            "CRITICAL GOVERNANCE WARNING: The 2014.01.01-2026.08.21 XAUUSD M1 history was already "
            "inspected in Stages 1-9 and is NOT an untouched Holdout. All p-values, CSCV PBO, "
            "Nested Walk-Forward OOS figures, and block bootstrap intervals are historical "
            "overfitting diagnostics on seen history, NOT independent forward confirmation."
        ),
        "candidates_in_cscv_universe": len(cids_35),
        "cscv_blocks_S": 12,
        "cscv_total_balanced_splits": len(all_splits),
        "cscv_PBO_MonthlySharpe": round(pbo_sharpe, 4),
        "cscv_Median_OOS_RelRank_MonthlySharpe": round(sorted(oos_rel_ranks_sharpe)[len(oos_rel_ranks_sharpe)//2], 4),
        "cscv_PBO_PenalizedNet": round(pbo_pennet, 4),
        "cscv_Median_OOS_RelRank_PenalizedNet": round(sorted(oos_rel_ranks_pennet)[len(oos_rel_ranks_pennet)//2], 4),
        "cscv_Top5_IS_Selected_Sharpe": is_best_sharpe_counts.most_common(5),
        "cscv_Top5_IS_Selected_PenNet": is_best_pennet_counts.most_common(5),
        "bootstrap_draws": B,
        "bootstrap_block_months_multitest": L,
    }
    (OUT_DIR / "04_overfitting_summary.json").write_text(json.dumps(overfit_summary, indent=2), encoding="utf-8")

    # =========================================================================
    # PART 4: PAIRED CIRCULAR MOVING-BLOCK BOOTSTRAP (L=3, 6, 12m; 5,000 DRAWS)
    #         FOR SHORTLISTED FINALIST CANDIDATES ACROSS ALL 4 TIERS
    # =========================================================================
    print("[04] Part 4: Running Paired Block Bootstrap (L=3,6,12m x 5,000 draws) on finalists ...")
    shortlist_ids = [
        "T70_A5_HC4P_NoE23E3_Plus_SoftGann2",
        "T80_B9_HC4PM30_NoSteamP_Plus_SoftEMA20_Gann1",
        "T80_B2_HC4PM30_Plus_SoftEMA20_Gann2",
        "T90_C2_HC4PM30_Plus_SoftEMA21_Gann1",
        "T90_C1_HC4P_Plus_SoftEMA20_Gann1",
        "T100_D2_HC4PM30_Plus_Soft_NotFullStack",
        "T100_D6_HB5_NoFS_Plus_Soft_NotFS_With_Mild30",
        "T100_D8_SoftAll_Minus_FullStack_And_M15gt30_E22",
    ]
    ref_ids = ["REF_R0_CONTROL", "REF_HB5", "REF_HC4", "REF_HC6_STEAM", "REF_HB5_T01_SOFT"]

    boot_rows = []
    for L_blk in (3, 6, 12):
        rng_l = random.Random(10000 + L_blk)
        nb = math.ceil(n_months / L_blk)
        idxs_L = []
        for _ in range(B):
            row_i = []
            for _k in range(nb):
                st = rng_l.randrange(n_months)
                for j in range(L_blk):
                    row_i.append((st + j) % n_months)
            idxs_L.append(row_i[:n_months])

        for cid in shortlist_ids:
            for rid in ref_ids:
                for mname, mdict in [
                    ("Net_USD", monthly_net),
                    ("Wins", monthly_wins),
                    ("Stops", monthly_stops),
                    ("S4", monthly_s4),
                    ("S5", monthly_s5),
                ]:
                    diff_vec = [mdict[cid][i] - mdict[rid][i] for i in range(n_months)]
                    obs_d = sum(diff_vec)
                    draws = sorted(sum(diff_vec[i] for i in idx) for idx in idxs_L)
                    lo95 = draws[int(0.025 * B)]
                    hi95 = draws[int(0.975 * B)]
                    frac_pos = sum(1 for x in draws if x > 0) / B
                    frac_neg = sum(1 for x in draws if x < 0) / B
                    boot_rows.append({
                        "CandidateID": cid,
                        "ReferenceID": rid,
                        "BlockMonths": L_blk,
                        "Metric": mname,
                        "ObservedDelta": obs_d,
                        "CI95_Lo": lo95,
                        "CI95_Hi": hi95,
                        "FracPositive": frac_pos,
                        "FracNegative": frac_neg,
                    })
    write_csv(OUT_DIR / "04_paired_block_bootstrap_top_candidates.csv", boot_rows)

    # =========================================================================
    # PART 5: PRINT KEY VALIDATION DIAGNOSTICS TO STDOUT
    # =========================================================================
    print("\n=== PART 1: NESTED WALK-FORWARD SUMMARY (9 UNSEEN OUTER YEARS: 2018-2026) ===")
    for r in nwf_summary_rows:
        pf_s = f"{r['OOS_PF']:.2f}" if r["OOS_PF"] is not None else "INF"
        rat = f"{r['NestedOOS_vs_OracleFixed_Ratio']:.3f}" if r["NestedOOS_vs_OracleFixed_Ratio"] is not None else "NA"
        print(f"  {r['FamilyOrBench']:30s} | {r['Type']:26s} | W={r['OOS_Wins']:4d} Stp={r['OOS_Stops']:2d}({r['OOS_StopPct']:4.2f}%) S4={r['OOS_S4Pct']:4.2f}% Net=${r['OOS_Net_USD']:+7.1f} PF={pf_s:>5s} R10k={r['OOS_R36_GE10000']} PosYr={r['OOS_PositiveFolds']}/9 Stab={r['InnerParam_ModalFreq']} OOS/Orac={rat}")

    print("\n=== PART 2: THRESHOLD SENSITIVITY CLIFF CHECK (ANY CLIFF_RISK?) ===")
    cliffs = [r for r in sens_rows if r["PlateauFlag"] == "CLIFF_RISK"]
    print(f"  Total sweep points={len(sens_rows)}, CLIFF_RISK count={len(cliffs)}")
    for r in cliffs:
        print(f"    CLIFF: {r['SweepName']} {r['ParamName']}={r['ParamValue']} -> Net=${r['Net']:+.1f} Stp={r['Stops']} R10k={r['R36_GE10000']} maxJump=${r['MaxNeighborNetJump_USD']:.1f}")
    print("\n  -- Sweep S5 (T100_D8 M5_AgEMA200_Max) FULL PROFILE --")
    for r in sens_rows:
        if r["SweepName"] == "S5_T100_D8_M5_AgainstEMA200_Lim":
            print(f"    M5<={str(r['ParamValue']):>4s} | W={r['Wins']:4d} ({r['Wins_PctR0']:5.1f}%) Stp={r['Stops']:2d} Net=${r['Net']:+7.1f} PF={r['PF']:.2f} R10k={r['R36_GE10000']} Flag={r['PlateauFlag']}")
    print("\n  -- Sweep S1 (T90 RelaxBand EMA24_Max with Gann>=1) FULL PROFILE --")
    for r in sens_rows:
        if r["SweepName"] == "S1_T90_RelaxBand_EMA24_Lim":
            print(f"    EMA<={r['ParamValue']:2d} | W={r['Wins']:4d} ({r['Wins_PctR0']:5.1f}%) Stp={r['Stops']:2d} Net=${r['Net']:+7.1f} PF={r['PF']:.2f} R10k={r['R36_GE10000']} E=${r['Early14_20_Net']:+6.1f} L=${r['Late21_26_Net']:+6.1f} Flag={r['PlateauFlag']}")
    print("\n  -- Sweep S4 (T100 FullStack EMA24_Min) FULL PROFILE --")
    for r in sens_rows:
        if r["SweepName"] == "S4_T100_FullStack_EMA24_Floor":
            print(f"    FS>={r['ParamValue']:2d} | W={r['Wins']:4d} ({r['Wins_PctR0']:5.1f}%) Stp={r['Stops']:2d} Net=${r['Net']:+7.1f} PF={r['PF']:.2f} R10k={r['R36_GE10000']} E=${r['Early14_20_Net']:+6.1f} L=${r['Late21_26_Net']:+6.1f} Flag={r['PlateauFlag']}")

    print("\n=== PART 3: CSCV PBO & MULTIPLE-TESTING SUMMARY ===")
    print(f"  CSCV PBO (Monthly Sharpe, 924 splits): {pbo_sharpe:.4f} | Median OOS RelRank: {overfit_summary['cscv_Median_OOS_RelRank_MonthlySharpe']:.4f}")
    print(f"  CSCV PBO (Penalized Net,  924 splits): {pbo_pennet:.4f} | Median OOS RelRank: {overfit_summary['cscv_Median_OOS_RelRank_PenalizedNet']:.4f}")
    print("  Top IS-selected (Sharpe):", overfit_summary["cscv_Top5_IS_Selected_Sharpe"])
    print("\n  -- Multiple-Testing Adjusted p-values for Shortlist vs R0 & vs HB5 (L=6m, B=5000) --")
    mt_idx = {(r["Reference"], r["CandidateID"]): r for r in mt_rows}
    for cid in shortlist_ids:
        r0m = mt_idx[("REF_R0_CONTROL", cid)]
        hbm = mt_idx[("REF_HB5", cid)]
        sfm = mt_idx[("REF_HB5_T01_SOFT", cid)]
        print(f"  {cid:46s} | vsR0: dNet=${r0m['Observed_NetDelta_USD']:+7.1f} p={r0m['Boot_OneSided_p_Raw']:.4f} qBH={r0m['BH_FDR_q_35cands']:.4f} maxT={r0m['White_MaxT_FWER_p_35cands']:.4f} | vsHB5: dNet=${hbm['Observed_NetDelta_USD']:+6.1f} p={hbm['Boot_OneSided_p_Raw']:.4f} qBH={hbm['BH_FDR_q_35cands']:.4f} | vsSOFT: dNet=${sfm['Observed_NetDelta_USD']:+7.1f} p={sfm['Boot_OneSided_p_Raw']:.4f} qBH={sfm['BH_FDR_q_35cands']:.4f}")

    print("\n=== PART 4: PAIRED BLOCK BOOTSTRAP (L=6m) vs R0 & vs HB5 FOR SHORTLIST ===")
    b_idx = {(r["CandidateID"], r["ReferenceID"], r["BlockMonths"], r["Metric"]): r for r in boot_rows}
    for cid in shortlist_ids:
        bn = b_idx[(cid, "REF_R0_CONTROL", 6, "Net_USD")]
        bs = b_idx[(cid, "REF_R0_CONTROL", 6, "Stops")]
        bw = b_idx[(cid, "REF_R0_CONTROL", 6, "Wins")]
        hn = b_idx[(cid, "REF_HB5", 6, "Net_USD")]
        print(f"  {cid:46s} | vsR0 Net: ${bn['ObservedDelta']:+7.1f} [{bn['CI95_Lo']:+7.1f}, {bn['CI95_Hi']:+7.1f}] P>0={bn['FracPositive']:.3f} | Stp: {bs['ObservedDelta']:+3.0f} [{bs['CI95_Lo']:+3.0f},{bs['CI95_Hi']:+3.0f}] | vsHB5 Net: ${hn['ObservedDelta']:+6.1f} [{hn['CI95_Lo']:+7.1f}, {hn['CI95_Hi']:+7.1f}] P>0={hn['FracPositive']:.3f}")


if __name__ == "__main__":
    main()
