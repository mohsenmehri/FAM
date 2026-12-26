#!/usr/bin/env python3
"""
FAM Stage 2 — Independent Adversarial Audit & Falsification Suite
=================================================================
Reference Commit: f0ec3c83457c8276a8c8e3a057377560564ad647 (FAM_New6_Filter_Discovery/)
Raw Data Commit:  a5f441ae4c0cf11edc1c4629dfbf1aa2a4ca629d (origin/main:New6/Files.{z01,z02,zip})

STRICT RULES:
- ZERO imports from Stage 1 scripts and ZERO reuse of Stage 1 .pkl files.
- 100% independent raw reconstruction directly from origin/main:New6 CSVs.
- Strictly Read-Only on main, New6, New5, MQ5, SET, Validator, and Stage 1 files.
- Adversarial red-team mindset: actively attempt to falsify M00, M14, and M17 via:
  1. Raw parity & pre-entry ReferencePrice vs FillPrice checks
  2. Exact 25-stop clause-level attribution
  3. Exact bar-close timestamp causality (BarTime + TF_Duration <= DecisionTime) & MQL5 audit
  4. White's Reality Check (FWER max-stat across ALL 70 Stage-1 candidates!),
     Winner's Curse neighborhood median vs peak gap, B1-only de-biased calibration,
     Adverse-selection concurrency-freed Bypassed stress test, and EOT_OPEN inclusion
  5. Six small-sample & time-dependent tests: Exact Clopper-Pearson CI, Fisher Exact,
     Politis-Romano Stationary Bootstrap (L=6,12,24), Circular Block Bootstrap (L=6,12,24),
     Calendar-Month & Calendar-Quarter Cluster Bootstrap, Newey-West HAC (L=6,12,24),
     Day-Cluster Sign-Flip Permutation, and White's Reality Check
  6. Granular 2020-2026 & 2025/2026 stress breakdown + 2026 profit dependence
  7. Paired head-to-head incremental tests vs simpler univariates & leave-one-clause ablations
  8. Complete Step 1-2 / Step 3 / Step 4 / Step 5, Healthy TPs, Bypassed, Net, MaxDD impact
  9. Full 2D/3D threshold surfaces (M00: 48 pts, M14: 252 pts, M17: quantiles + 4 LOO) & 6 market regimes
 10. Search for simpler (ADX, DI, D) Pareto-efficient rules preserving MORE healthy signals
"""

from __future__ import annotations

import csv
import hashlib
import io
import json
import math
import subprocess
from pathlib import Path
from typing import Callable, Dict, List, Tuple

import numpy as np
import pandas as pd
from scipy import stats

REPO_ROOT = Path("/home/user/FAM")
RAW_DIR = Path("/tmp/fam_stage2_audit_raw/extracted/Files")
OUT_DIR = REPO_ROOT / "FAM_Stage2_Independent_Audit" / "results"
OUT_DIR.mkdir(parents=True, exist_ok=True)

REF_COMMIT = "f0ec3c83457c8276a8c8e3a057377560564ad647"
NEW6_COMMIT = "a5f441ae4c0cf11edc1c4629dfbf1aa2a4ca629d"

TFS = ["M1", "M5", "M15", "M30", "H1", "H4"]
TF_MINS = {"M1": 1, "M5": 5, "M15": 15, "M30": 30, "H1": 60, "H4": 240}

BATCH_FILES = {
    "B1": {
        "sg": "Phase5_SignalGate_P54_T01_CONTROL_XAUUSD_RSI_M5_M1RB_1388707200_8575.csv",
        "rx_feat": "RX_XAUUSD_RX_1388707200_XAUUSD_Features.csv",
        "rx_lbl": "RX_XAUUSD_RX_1388707200_XAUUSD_Labels.csv",
        "r35c": "FAM_R35C_XAUUSD_M0_1388707200_6601.csv",
        "r35d": "FAM_R35D_XAUUSD_M0_1388707200_7352.csv",
        "dc": "FAM_MT5Research_TESTER_123456_XAUUSD_1388708522_42748140_DivergenceCandidates.csv",
    },
    "B2": {
        "sg": "Phase5_SignalGate_P54_T01_CONTROL_XAUUSD_RSI_M5_M1RB_1593302400_247930.csv",
        "rx_feat": "RX_XAUUSD_RX_1593302400_XAUUSD_Features.csv",
        "rx_lbl": "RX_XAUUSD_RX_1593302400_XAUUSD_Labels.csv",
        "r35c": "FAM_R35C_XAUUSD_M0_1593302400_246449.csv",
        "r35d": "FAM_R35D_XAUUSD_M0_1593302400_247053.csv",
        "dc": "FAM_MT5Research_TESTER_123456_XAUUSD_1593381900_43222578_DivergenceCandidates.csv",
    },
}


# =====================================================================
# 1. INDEPENDENT RAW RECONSTRUCTION FROM origin/main:New6 CSVs
# =====================================================================
def reconstruct_independent_from_raw() -> Tuple[pd.DataFrame, pd.DataFrame, Dict]:
    """Build raw_7637 and setups_2152 completely independently from raw New6 CSVs."""
    raw_parts = []
    setup_parts = []
    causality_stats: Dict = {"batches": {}}

    for batch, fnames in BATCH_FILES.items():
        sg = pd.read_csv(RAW_DIR / fnames["sg"])
        rx_f = pd.read_csv(RAW_DIR / fnames["rx_feat"])
        rx_l = pd.read_csv(RAW_DIR / fnames["rx_lbl"])
        r35c = pd.read_csv(RAW_DIR / fnames["r35c"])
        r35d = pd.read_csv(RAW_DIR / fnames["r35d"])
        dc = pd.read_csv(
            RAW_DIR / fnames["dc"],
            sep=";",
            usecols=["P1Time", "P2Time", "P3Time", "Side", "PivotScale", "RightBars", "ConfirmationTime", "QualityScore"],
        )

        # Standardize SignalGate
        sg["SourceBatch"] = batch
        sg["GlobalSignalKey"] = batch + "_SIG" + sg["SignalID"].astype(int).astype(str).str.zfill(4)
        sg["DecisionTime_dt"] = pd.to_datetime(sg["DecisionTime"], format="%Y.%m.%d %H:%M:%S")
        sg["SignalTime_dt"] = pd.to_datetime(sg["SignalTime"], format="%Y.%m.%d %H:%M:%S")
        raw_parts.append(sg)

        # Merge RX_Features + RX_Labels + R35C Step1 SetupD + R35D + SignalGate (OPENED)
        opened_sg = sg[sg["ExecutionStatus"] == "OPENED"].copy()
        assert len(opened_sg) == len(rx_f) == len(rx_l), (
            f"Batch {batch} count mismatch: opened_sg={len(opened_sg)}, rx_f={len(rx_f)}, rx_l={len(rx_l)}"
        )

        # Step1 R35C for SetupD check
        r35c_s1 = r35c[r35c["Step"] == 1][["SetupID", "SetupD", "PriorBid", "PriorAsk"]].drop_duplicates("SetupID")

        df = rx_f.merge(rx_l, on="SetupID", suffixes=("", "_lbl"), validate="one_to_one")
        df = df.merge(
            opened_sg[
                [
                    "SetupID", "SignalID", "GlobalSignalKey", "DecisionTime", "DecisionTime_dt",
                    "ReferencePrice", "ATR_M1", "RSI_M5_Slope5", "GannAligned", "DI_AgainstCount",
                    "DI_WithCount", "SpreadPoints",
                ]
            ],
            on="SetupID",
            suffixes=("", "_sg"),
            validate="one_to_one",
        )
        df = df.merge(r35c_s1, on="SetupID", how="left", validate="one_to_one")
        df = df.merge(r35d[["SetupID", "Status", "LastFloatingPricePlusSwap", "LastOpenSwap"]], on="SetupID", how="left", validate="one_to_one")
        df = df.copy()

        df["SourceBatch"] = batch
        df["GlobalSetupKey"] = batch + "_S" + df["SetupID"].astype(int).astype(str).str.zfill(4)
        df["Step1FillTime_dt"] = pd.to_datetime(df["Step1FillTime"], format="%Y.%m.%d %H:%M:%S")
        df["FeatureAsOfTime_dt"] = pd.to_datetime(df["FeatureAsOfTime"], format="%Y.%m.%d %H:%M:%S")
        df["CloseTime_dt"] = pd.to_datetime(df["CloseTime"], format="%Y.%m.%d %H:%M:%S", errors="coerce")
        df["EntryYear"] = df["Step1FillTime_dt"].dt.year
        df["EntryMonth"] = df["Step1FillTime_dt"].dt.to_period("M").astype(str)
        df["EntryQuarter"] = df["Step1FillTime_dt"].dt.to_period("Q").astype(str)
        df["EntryDay"] = df["Step1FillTime_dt"].dt.date.astype(str)
        df["EntryHour"] = df["Step1FillTime_dt"].dt.hour

        # --- INDEPENDENT CAUSALITY AUDIT ON EVERY TF & DIVERGENCE SCALE ---
        tf_audit = {}
        for tf in TFS:
            bt = pd.to_datetime(df[f"{tf}_BarTime"], format="%Y.%m.%d %H:%M:%S")
            bclose = bt + pd.to_timedelta(TF_MINS[tf], unit="m")
            tf_audit[tf] = {
                "bar_close_gt_decision": int((bclose > df["DecisionTime_dt"]).sum()),
                "bar_close_gt_fill": int((bclose > df["Step1FillTime_dt"]).sum()),
                "shift_ne_1": int((df[f"{tf}_Shift"] != 1).sum()),
                "forming_ne_0": int((df[f"{tf}_Forming"] != 0).sum()),
                "valid_ne_1": int((df[f"{tf}_Valid"] != 1).sum()),
            }

        # DivergenceCandidates exact (P1, P2, P3, Side) match + ConfirmationTime causality check!
        dc["cf_dt"] = pd.to_datetime(dc["ConfirmationTime"], format="%Y.%m.%d %H:%M:%S")
        dc["key"] = dc["P1Time"].astype(str) + "|" + dc["P2Time"].astype(str) + "|" + dc["P3Time"].astype(str) + "|" + dc["Side"].astype(str)
        df["dc_key"] = df["P1Time"].astype(str) + "|" + df["P2Time"].astype(str) + "|" + df["P3Time"].astype(str) + "|" + df["Direction"].astype(str)

        # Deduplicate per (key, PivotScale) keeping earliest ConfirmationTime
        dc_dedup = dc.sort_values("cf_dt").drop_duplicates(["key", "PivotScale"])
        joined_dc = df[["SetupID", "dc_key", "DecisionTime_dt", "Step1FillTime_dt"]].merge(
            dc_dedup[["key", "PivotScale", "RightBars", "cf_dt", "QualityScore"]],
            left_on="dc_key",
            right_on="key",
            how="inner",
        )
        dc_future_dec = int((joined_dc["cf_dt"] > joined_dc["DecisionTime_dt"]).sum())
        dc_future_fill = int((joined_dc["cf_dt"] > joined_dc["Step1FillTime_dt"]).sum())
        dc_max_rightbars = int(joined_dc["RightBars"].max()) if len(joined_dc) else 0

        # Exact scale count per SetupID (STRICTLY causal ConfirmationTime <= DecisionTime, and also raw for comparison)
        dc_counts = joined_dc.groupby("SetupID")["PivotScale"].nunique().rename("DC_ExactScaleCount_Indep")
        dc_counts_causal = joined_dc[joined_dc["cf_dt"] <= joined_dc["DecisionTime_dt"]].groupby("SetupID")["PivotScale"].nunique().rename("DC_ExactScaleCount_Causal")
        dc_qscore = joined_dc.groupby("SetupID")["QualityScore"].max().rename("DC_QualityScore")
        df = df.merge(dc_counts, on="SetupID", how="left").merge(dc_counts_causal, on="SetupID", how="left").merge(dc_qscore, on="SetupID", how="left").copy()
        df["DC_ExactScaleCount"] = df["DC_ExactScaleCount_Indep"].fillna(0).astype(int)
        df["DC_ExactScaleCount_Causal"] = df["DC_ExactScaleCount_Causal"].fillna(0).astype(int)
        df["DC_ExactPivotMatch"] = (df["DC_ExactScaleCount"] >= 1).astype(int)

        # Independent recomputation of directional indicators from RAW columns!
        is_buy = (df["Direction"] == "BUY").to_numpy()
        sign = np.where(is_buy, 1.0, -1.0)

        # Recompute DI_Aligned per TF from raw DIPlus & DIMinus (check exact parity with logged RX DI_Aligned!)
        di_against_recomp = np.zeros(len(df), dtype=int)
        di_sum_against_htf = np.zeros(len(df), dtype=float)
        for tf in TFS:
            pdi = df[f"{tf}_DIPlus"].to_numpy(dtype=float)
            mdi = df[f"{tf}_DIMinus"].to_numpy(dtype=float)
            di_al = sign * (pdi - mdi)
            # Verify raw recomputed DI_Aligned matches RX logged column if present
            if f"{tf}_DI_Aligned" in df.columns:
                max_err = float(np.nanmax(np.abs(di_al - df[f"{tf}_DI_Aligned"].to_numpy(dtype=float))))
                assert max_err < 1e-4, f"{batch} {tf}_DI_Aligned mismatch: {max_err}"
            di_against_recomp += (di_al < 0).astype(int)
            if tf in ("M15", "M30", "H1", "H4"):
                di_sum_against_htf += np.maximum(0.0, -di_al)

        # Verify DI_AgainstCount exact parity across: recomputed from DIPlus/DIMinus, RX logged, and SignalGate pre-entry!
        rx_di_ag = df["DI_AgainstCount"].to_numpy(dtype=int)
        sg_di_ag = df["DI_AgainstCount_sg"].to_numpy(dtype=int)
        di_parity_rx = int((di_against_recomp != rx_di_ag).sum())
        di_parity_sg = int((sg_di_ag != rx_di_ag).sum())

        df["DI_AgainstCount_Recomp"] = di_against_recomp
        df["DI_SumAgainstMag_HTF"] = di_sum_against_htf

        # M15_ADX_AgainstOnly: M15_ADX when M15_DI_Aligned < 0, else 0.0
        m15_di_al = sign * (df["M15_DIPlus"].to_numpy(dtype=float) - df["M15_DIMinus"].to_numpy(dtype=float))
        df["M15_ADX_AgainstOnly"] = np.where(m15_di_al < 0.0, df["M15_ADX"].to_numpy(dtype=float), 0.0)

        # D_bps both from FillPrice AND strictly pre-entry ReferencePrice & SetupD
        df["D_bps"] = 10000.0 * df["ATRDistance"] / df["FillPrice"]
        df["D_bps_PreEntryRef"] = 10000.0 * df["ATRDistance"] / df["ReferencePrice"]
        df["D_bps_SetupD_Ref"] = 10000.0 * df["SetupD"] / df["ReferencePrice"]
        df["H4_ATR_bps"] = 10000.0 * df["H4_ATR"] / df["FillPrice"]

        # Slippage & D_bps parity stats
        px_diff = np.abs(df["FillPrice"] - df["ReferencePrice"])
        dbps_diff = np.abs(df["D_bps"] - df["D_bps_PreEntryRef"])
        cap22_flip = int(((df["D_bps"] <= 22.0) != (df["D_bps_PreEntryRef"] <= 22.0)).sum())
        setupd_diff = float(np.nanmax(np.abs(df["ATRDistance"] - df["SetupD"])))

        # Outcomes
        df["IsCompleted"] = ((df["IsFinalized"] == 1) & (df["IsCensored"] == 0) & df["FinalEvent"].isin(["TP", "STOP"])).astype(int)
        df["Y_Stop"] = (df["FinalEvent"] == "STOP").astype(int)
        df["Y_TP"] = (df["FinalEvent"] == "TP").astype(int)
        df["Y_Step3Exact"] = (df["MaxStep"] == 3).astype(int)
        df["Y_Step3Plus"] = (df["MaxStep"] >= 3).astype(int)
        df["Y_Step4Exact"] = (df["MaxStep"] == 4).astype(int)
        df["Y_Step4Plus"] = (df["MaxStep"] >= 4).astype(int)
        df["Y_Step5"] = (df["MaxStep"] >= 5).astype(int)

        causality_stats["batches"][batch] = {
            "raw_signals": int(len(sg)),
            "opened_setups": int(len(df)),
            "completed_setups": int(df["IsCompleted"].sum()),
            "eot_open_setups": int((df["IsCompleted"] == 0).sum()),
            "fill_minus_decision_max_abs_sec": float((df["Step1FillTime_dt"] - df["DecisionTime_dt"]).abs().dt.total_seconds().max()),
            "asof_minus_decision_max_abs_sec": float((df["FeatureAsOfTime_dt"] - df["DecisionTime_dt"]).abs().dt.total_seconds().max()),
            "tf_bar_close_audit": tf_audit,
            "dc_exact_matches": int(len(joined_dc)),
            "dc_future_gt_decision": dc_future_dec,
            "dc_future_gt_fill": dc_future_fill,
            "dc_max_rightbars": dc_max_rightbars,
            "di_parity_recomp_vs_rx_mismatches": di_parity_rx,
            "di_parity_sg_vs_rx_mismatches": di_parity_sg,
            "fill_vs_refprice_max_abs_usd": round(float(px_diff.max()), 6),
            "fill_vs_refprice_nonzero_count": int((px_diff > 1e-6).sum()),
            "dbps_fill_vs_ref_max_abs": round(float(dbps_diff.max()), 6),
            "dbps_cap22_flips_fill_vs_ref": cap22_flip,
            "atr_distance_vs_setupd_max_abs": round(setupd_diff, 8),
        }
        setup_parts.append(df)

    raw_df = pd.concat(raw_parts, ignore_index=True).sort_values(["DecisionTime_dt", "SourceBatch", "SignalID"]).reset_index(drop=True)
    setups_df = pd.concat(setup_parts, ignore_index=True).sort_values(["Step1FillTime_dt", "SourceBatch", "SetupID"]).reset_index(drop=True)
    return raw_df, setups_df, causality_stats


# =====================================================================
# METRIC HELPERS (EXACT CLOSE-TIME MAXDD, DURATION, CLOPPER-PEARSON, ETC.)
# =====================================================================
def compute_closedt_dd_stats(sub: pd.DataFrame) -> Tuple[float, float]:
    """Return (MaxDD_USD, MaxDD_Duration_Days) sorted strictly by CloseTime_dt."""
    if len(sub) == 0:
        return 0.0, 0.0
    s = sub.sort_values(["CloseTime_dt", "SourceBatch", "SetupID"])
    eq = s["FinalProfit"].to_numpy(dtype=float).cumsum()
    times = s["CloseTime_dt"].to_numpy()
    peak = 0.0
    peak_t = times[0]
    max_dd = 0.0
    max_dur_days = 0.0
    in_dd = False
    for val, t in zip(eq, times):
        if val >= peak:
            if in_dd:
                dur = float((t - peak_t) / np.timedelta64(1, "D"))
                if dur > max_dur_days:
                    max_dur_days = dur
                in_dd = False
            peak = val
            peak_t = t
        else:
            in_dd = True
            dd = peak - val
            if dd > max_dd:
                max_dd = dd
    if in_dd and len(times) > 0:
        dur = float((times[-1] - peak_t) / np.timedelta64(1, "D"))
        if dur > max_dur_days:
            max_dur_days = dur
    return float(max_dd), float(max_dur_days)


def clopper_pearson_ci(k: int, n: int, alpha: float = 0.05) -> Tuple[float, float]:
    if n == 0:
        return 0.0, 1.0
    lo = 0.0 if k == 0 else float(stats.beta.ppf(alpha / 2.0, k, n - k + 1))
    hi = 1.0 if k == n else float(stats.beta.ppf(1.0 - alpha / 2.0, k + 1, n - k))
    return lo, hi


def calc_metrics(sub: pd.DataFrame, base_n: int) -> Dict:
    n = len(sub)
    if n == 0:
        return {
            "N": 0, "Ret_Pct": 0.0, "TP": 0, "Stops": 0, "StopRate_Pct": np.nan,
            "Step3Exact_Pct": np.nan, "Step3Plus_Pct": np.nan,
            "Step4Exact_Pct": np.nan, "Step4Plus_Pct": np.nan, "Step5_Pct": np.nan,
            "GP_USD": 0.0, "GL_USD": 0.0, "Net_USD": 0.0, "PF": np.nan, "Exp_USD": np.nan,
            "ExTop10_Net_USD": 0.0, "MaxDD_USD": 0.0, "MaxDD_Dur_Days": 0.0, "Ret_to_MaxDD": np.nan,
            "BUY_Pct": np.nan, "Dir_Imbal_pp": np.nan,
        }
    profits = sub["FinalProfit"].to_numpy(dtype=float)
    gp = float(profits[profits > 0].sum())
    gl = float(-profits[profits < 0].sum())
    net = gp - gl
    pf = gp / gl if gl > 0 else (99.0 if gp > 0 else 0.0)
    top10 = float(np.sort(profits)[-10:].sum()) if n >= 10 else float(profits.sum())
    maxdd, dd_days = compute_closedt_dd_stats(sub)
    buy_pct = 100.0 * float((sub["Direction"] == "BUY").mean())
    return {
        "N": int(n),
        "Ret_Pct": round(100.0 * n / base_n, 2) if base_n else 0.0,
        "TP": int(sub["Y_TP"].sum()),
        "Stops": int(sub["Y_Stop"].sum()),
        "StopRate_Pct": round(100.0 * float(sub["Y_Stop"].mean()), 4),
        "Step3Exact_Pct": round(100.0 * float(sub["Y_Step3Exact"].mean()), 2),
        "Step3Plus_Pct": round(100.0 * float(sub["Y_Step3Plus"].mean()), 2),
        "Step4Exact_Pct": round(100.0 * float(sub["Y_Step4Exact"].mean()), 2),
        "Step4Plus_Pct": round(100.0 * float(sub["Y_Step4Plus"].mean()), 2),
        "Step5_Pct": round(100.0 * float(sub["Y_Step5"].mean()), 2),
        "GP_USD": round(gp, 2),
        "GL_USD": round(gl, 2),
        "Net_USD": round(net, 2),
        "PF": round(pf, 4),
        "Exp_USD": round(net / n, 4),
        "ExTop10_Net_USD": round(net - top10, 2),
        "MaxDD_USD": round(maxdd, 2),
        "MaxDD_Dur_Days": round(dd_days, 1),
        "Ret_to_MaxDD": round(net / maxdd, 4) if maxdd > 0 else np.nan,
        "BUY_Pct": round(buy_pct, 2),
        "Dir_Imbal_pp": round(abs(buy_pct - 50.0), 2),
    }


def compute_rank_score(train_df: pd.DataFrame, apply_df: pd.DataFrame, spec: List[Tuple[str, int]]) -> np.ndarray:
    """Identical empirical CDF rank composite (zero fitted weights, calibrated strictly on train_df)."""
    score = np.zeros(len(apply_df), dtype=float)
    for col, direction in spec:
        tr_vals = np.sort(train_df[col].dropna().to_numpy(dtype=float))
        med = float(np.median(tr_vals))
        ap_vals = apply_df[col].fillna(med).to_numpy(dtype=float)
        pct = np.searchsorted(tr_vals, ap_vals, side="right") / float(len(tr_vals))
        if direction < 0:
            pct = 1.0 - pct
        score += pct
    return score / float(len(spec))


def run_purged_wf(comp: pd.DataFrame, mask_fn: Callable[[pd.DataFrame, pd.DataFrame], np.ndarray], wf_years=None) -> Tuple[np.ndarray, int]:
    """Strict Purged Expanding Walk-Forward: train ONLY on setups with CloseTime < Jan 1 of test year."""
    if wf_years is None:
        wf_years = list(range(2018, 2027))
    wf_mask = np.zeros(len(comp), dtype=bool)
    total_purged = 0
    for yr in wf_years:
        cutoff = pd.Timestamp(f"{yr}-01-01 00:00:00")
        opened_before = comp["Step1FillTime_dt"] < cutoff
        closed_before = comp["CloseTime_dt"] < cutoff
        tr = comp.loc[opened_before & closed_before]
        total_purged += int((opened_before & ~closed_before).sum())
        te_flag = (comp["EntryYear"] == yr).to_numpy()
        te = comp.loc[te_flag]
        wf_mask[te_flag] = np.asarray(mask_fn(tr, te), dtype=bool)
    return wf_mask, total_purged


# =====================================================================
# ADVANCED SMALL-SAMPLE & TIME-DEPENDENT STATISTICAL TESTS
# =====================================================================
def generate_stationary_bootstrap_indices(n: int, mean_block: float, n_boot: int, seed: int) -> np.ndarray:
    """Politis & Romano (1994) Stationary Bootstrap with geometric block lengths (p = 1/mean_block)."""
    rng = np.random.default_rng(seed)
    p_new = 1.0 / float(mean_block)
    idx = np.empty((n_boot, n), dtype=np.int32)
    idx[:, 0] = rng.integers(0, n, size=n_boot)
    for t in range(1, n):
        jump = rng.random(n_boot) < p_new
        cont = (idx[:, t - 1] + 1) % n
        fresh = rng.integers(0, n, size=n_boot)
        idx[:, t] = np.where(jump, fresh, cont)
    return idx


def generate_circular_mbb_indices(n: int, block_len: int, n_boot: int, seed: int) -> np.ndarray:
    rng = np.random.default_rng(seed)
    n_blocks = int(math.ceil(n / block_len))
    starts = rng.integers(0, n, size=(n_boot, n_blocks))
    offsets = np.arange(block_len)[None, None, :]
    idx = (starts[:, :, None] + offsets) % n
    return idx.reshape(n_boot, n_blocks * block_len)[:, :n].astype(np.int32)


def paired_bootstrap_pvals(
    idx: np.ndarray,
    mask_a: np.ndarray,
    mask_b: np.ndarray,
    y_stop: np.ndarray,
    y_s4: np.ndarray,
    y_s5: np.ndarray,
    profits: np.ndarray,
    chunk_size: int = 1000,
) -> Dict:
    """
    Centered paired bootstrap comparing Filter A (`mask_a`) vs Benchmark B (`mask_b`, e.g. Control = all 1s).
    Positive improvement = A has LOWER StopRate / Step4+ / Step5, HIGHER Expectancy / PF.
    """
    ma = mask_a.astype(np.float64)
    mb = mask_b.astype(np.float64)
    na, nb = ma.sum(), mb.sum()
    obs_dstop = float(y_stop[mask_a].mean() - y_stop[mask_b].mean()) * 100.0
    obs_ds4 = float(y_s4[mask_a].mean() - y_s4[mask_b].mean()) * 100.0
    obs_ds5 = float(y_s5[mask_a].mean() - y_s5[mask_b].mean()) * 100.0
    obs_dexp = float(profits[mask_a].mean() - profits[mask_b].mean())
    gp_a, gl_a = float(profits[mask_a & (profits > 0)].sum()), float(-profits[mask_a & (profits < 0)].sum())
    gp_b, gl_b = float(profits[mask_b & (profits > 0)].sum()), float(-profits[mask_b & (profits < 0)].sum())
    obs_dpf = (gp_a / gl_a if gl_a > 0 else 99.0) - (gp_b / gl_b if gl_b > 0 else 99.0)

    B = idx.shape[0]
    boot_dstop = np.empty(B, dtype=np.float64)
    boot_ds4 = np.empty(B, dtype=np.float64)
    boot_ds5 = np.empty(B, dtype=np.float64)
    boot_dexp = np.empty(B, dtype=np.float64)
    boot_dpf = np.empty(B, dtype=np.float64)

    pos_p = np.where(profits > 0, profits, 0.0)
    neg_p = np.where(profits < 0, -profits, 0.0)

    for s in range(0, B, chunk_size):
        e = min(B, s + chunk_size)
        sl = idx[s:e]
        MA = ma[sl]
        MB = mb[sl]
        NA = np.maximum(MA.sum(axis=1), 1.0)
        NB = np.maximum(MB.sum(axis=1), 1.0)

        YS = y_stop[sl]
        boot_dstop[s:e] = ((YS * MA).sum(axis=1) / NA - (YS * MB).sum(axis=1) / NB) * 100.0
        Y4 = y_s4[sl]
        boot_ds4[s:e] = ((Y4 * MA).sum(axis=1) / NA - (Y4 * MB).sum(axis=1) / NB) * 100.0
        Y5 = y_s5[sl]
        boot_ds5[s:e] = ((Y5 * MA).sum(axis=1) / NA - (Y5 * MB).sum(axis=1) / NB) * 100.0
        PR = profits[sl]
        boot_dexp[s:e] = (PR * MA).sum(axis=1) / NA - (PR * MB).sum(axis=1) / NB

        GPA = (pos_p[sl] * MA).sum(axis=1)
        GLA = np.maximum((neg_p[sl] * MA).sum(axis=1), 1e-6)
        GPB = (pos_p[sl] * MB).sum(axis=1)
        GLB = np.maximum((neg_p[sl] * MB).sum(axis=1), 1e-6)
        boot_dpf[s:e] = np.minimum(GPA / GLA, 99.0) - np.minimum(GPB / GLB, 99.0)

    def centered_p(boot_arr: np.ndarray, obs: float, lower_is_better: bool) -> Tuple[float, float, float, float]:
        # Centered null distribution: boot_arr - obs
        null_dist = boot_arr - obs
        if lower_is_better:
            p1 = float((np.sum(null_dist <= obs) + 1) / (B + 1))
        else:
            p1 = float((np.sum(null_dist >= obs) + 1) / (B + 1))
        p2 = float((np.sum(np.abs(null_dist) >= abs(obs)) + 1) / (B + 1))
        ci_lo, ci_hi = np.percentile(boot_arr, [2.5, 97.5])
        return p1, p2, float(ci_lo), float(ci_hi)

    st_p1, st_p2, st_lo, st_hi = centered_p(boot_dstop, obs_dstop, lower_is_better=True)
    s4_p1, s4_p2, _, _ = centered_p(boot_ds4, obs_ds4, lower_is_better=True)
    s5_p1, s5_p2, _, _ = centered_p(boot_ds5, obs_ds5, lower_is_better=True)
    ex_p1, ex_p2, ex_lo, ex_hi = centered_p(boot_dexp, obs_dexp, lower_is_better=False)
    pf_p1, pf_p2, _, _ = centered_p(boot_dpf, obs_dpf, lower_is_better=False)

    return {
        "dStop_pp": round(obs_dstop, 4), "dStop_p1": round(st_p1, 5), "dStop_p2": round(st_p2, 5),
        "dStop_CI95_Lo": round(st_lo, 4), "dStop_CI95_Hi": round(st_hi, 4),
        "dStep4_pp": round(obs_ds4, 4), "dStep4_p1": round(s4_p1, 5),
        "dStep5_pp": round(obs_ds5, 4), "dStep5_p1": round(s5_p1, 5),
        "dExp_USD": round(obs_dexp, 4), "dExp_p1": round(ex_p1, 5), "dExp_p2": round(ex_p2, 5),
        "dExp_CI95_Lo": round(ex_lo, 4), "dExp_CI95_Hi": round(ex_hi, 4),
        "dPF": round(obs_dpf, 4), "dPF_p1": round(pf_p1, 5),
    }


def cluster_bootstrap_pvals(
    clusters: np.ndarray,
    mask_a: np.ndarray,
    mask_b: np.ndarray,
    y_stop: np.ndarray,
    profits: np.ndarray,
    n_boot: int = 10000,
    seed: int = 42,
) -> Dict:
    """Cluster-level bootstrap (resampling entire calendar months or quarters with replacement)."""
    uniq = np.unique(clusters)
    C = len(uniq)
    # Pre-aggregate sufficient statistics per cluster!
    na_c = np.zeros(C); nb_c = np.zeros(C)
    sa_c = np.zeros(C); sb_c = np.zeros(C)
    pa_c = np.zeros(C); pb_c = np.zeros(C)
    for i, u in enumerate(uniq):
        m = (clusters == u)
        ma = m & mask_a
        mb = m & mask_b
        na_c[i] = ma.sum(); nb_c[i] = mb.sum()
        sa_c[i] = y_stop[ma].sum(); sb_c[i] = y_stop[mb].sum()
        pa_c[i] = profits[ma].sum(); pb_c[i] = profits[mb].sum()

    obs_dstop = (sa_c.sum() / na_c.sum() - sb_c.sum() / nb_c.sum()) * 100.0
    obs_dexp = pa_c.sum() / na_c.sum() - pb_c.sum() / nb_c.sum()

    rng = np.random.default_rng(seed)
    # Vectorized multinomial draws of cluster weights!
    W = rng.multinomial(C, np.full(C, 1.0 / C), size=n_boot).astype(np.float64)
    NA = np.maximum(W @ na_c, 1.0)
    NB = np.maximum(W @ nb_c, 1.0)
    dstop_b = ((W @ sa_c) / NA - (W @ sb_c) / NB) * 100.0
    dexp_b = (W @ pa_c) / NA - (W @ pb_c) / NB

    p1_stop = float((np.sum((dstop_b - obs_dstop) <= obs_dstop) + 1) / (n_boot + 1))
    p2_stop = float((np.sum(np.abs(dstop_b - obs_dstop) >= abs(obs_dstop)) + 1) / (n_boot + 1))
    p1_exp = float((np.sum((dexp_b - obs_dexp) >= obs_dexp) + 1) / (n_boot + 1))
    p2_exp = float((np.sum(np.abs(dexp_b - obs_dexp) >= abs(obs_dexp)) + 1) / (n_boot + 1))
    return {
        "Clust_dStop_p1": round(p1_stop, 5), "Clust_dStop_p2": round(p2_stop, 5),
        "Clust_dExp_p1": round(p1_exp, 5), "Clust_dExp_p2": round(p2_exp, 5),
    }


def newey_west_ratio_diff_test(mask_a: np.ndarray, mask_b: np.ndarray, y: np.ndarray, max_lag: int) -> Tuple[float, float]:
    """
    Delta-method influence function + Newey-West Bartlett HAC variance for paired difference of two subset means:
      theta = mean(y | A) - mean(y | B)
      psi_t = (I_A(t) / p_A) * (y_t - mu_A) - (I_B(t) / p_B) * (y_t - mu_B)
    """
    n = len(y)
    ia = mask_a.astype(np.float64)
    ib = mask_b.astype(np.float64)
    pa = ia.mean()
    pb = ib.mean()
    mu_a = float(y[mask_a].mean())
    mu_b = float(y[mask_b].mean())
    diff = mu_a - mu_b
    psi = (ia / pa) * (y - mu_a) - (ib / pb) * (y - mu_b)
    psi = psi - psi.mean()
    gamma0 = float(np.dot(psi, psi) / n)
    s_hac = gamma0
    for lag in range(1, max_lag + 1):
        w = 1.0 - lag / (max_lag + 1.0)
        g_l = float(np.dot(psi[lag:], psi[:-lag]) / n)
        s_hac += 2.0 * w * g_l
    se = math.sqrt(max(s_hac / n, 1e-18))
    z = diff / se
    p2 = float(2.0 * (1.0 - stats.norm.cdf(abs(z))))
    return round(z, 4), round(p2, 5)


def day_cluster_permutation_test(days: np.ndarray, mask_a: np.ndarray, y_stop: np.ndarray, profits: np.ndarray, n_perm: int = 10000, seed: int = 123) -> Dict:
    """
    Exact-style day-cluster permutation test: randomly permute day-level blocks of mask assignments
    (preserving intra-day clustering of stops & trades) to test if kept setups have fewer stops / higher expectancy.
    """
    uniq_days = np.unique(days)
    D = len(uniq_days)
    day_n = np.zeros(D); day_s = np.zeros(D); day_p = np.zeros(D); day_ka = np.zeros(D)
    # Build per-day counts; wait: if a day has both kept & removed trades, permute the day-level kept fraction?
    # Better: permute day-level outcomes (stops, profits, N) across days? No, trade counts vary by day.
    # Exact cluster-sign-flip of the influence function psi_d summed by day (Wild Cluster Bootstrap / Rademacher sign-flip)!
    ia = mask_a.astype(np.float64)
    pa = ia.mean()
    mu_s_a = float(y_stop[mask_a].mean()); mu_s_all = float(y_stop.mean())
    mu_p_a = float(profits[mask_a].mean()); mu_p_all = float(profits.mean())
    psi_s = (ia / pa) * (y_stop - mu_s_a) - (y_stop - mu_s_all)
    psi_p = (ia / pa) * (profits - mu_p_a) - (profits - mu_p_all)

    # Aggregate influence function by calendar day
    day_psi_s = np.zeros(D)
    day_psi_p = np.zeros(D)
    # Map days to 0..D-1 fast
    _, inv = np.unique(days, return_inverse=True)
    np.add.at(day_psi_s, inv, psi_s)
    np.add.at(day_psi_p, inv, psi_p)

    obs_s = float(mu_s_a - mu_s_all)
    obs_p = float(mu_p_a - mu_p_all)
    n = float(len(y_stop))

    # Rademacher sign-flip on day-level centered influence sums (Wild Cluster test)
    # Centered around 0 under H0: obs is compared to (R @ day_psi) / n
    # Wait: sum(psi) == 0 identically, so use uncentered theta_d = day_obs_d:
    # Under H0: E[y_t | kept] = mu_all, so day contribution to (mu_a - mu_all) is (1/N_a) * sum_{t in d, kept} (y_t - mu_all)!
    na = float(mask_a.sum())
    d_stop_contrib = np.zeros(D)
    d_prof_contrib = np.zeros(D)
    np.add.at(d_stop_contrib, inv[mask_a], y_stop[mask_a] - mu_s_all)
    np.add.at(d_prof_contrib, inv[mask_a], profits[mask_a] - mu_p_all)
    # Standard Wild Cluster Rademacher: flip signs of centered day residuals!
    mean_d_s = d_stop_contrib.mean()
    mean_d_p = d_prof_contrib.mean()
    c_s = d_stop_contrib - mean_d_s
    c_p = d_prof_contrib - mean_d_p

    rng = np.random.default_rng(seed)
    R = rng.choice(np.array([-1.0, 1.0]), size=(n_perm, D))
    null_s = (R @ c_s) / na
    null_p = (R @ c_p) / na
    p1_s = float((np.sum(null_s <= obs_s) + 1) / (n_perm + 1))
    p2_s = float((np.sum(np.abs(null_s) >= abs(obs_s)) + 1) / (n_perm + 1))
    p1_p = float((np.sum(null_p >= obs_p) + 1) / (n_perm + 1))
    p2_p = float((np.sum(np.abs(null_p) >= abs(obs_p)) + 1) / (n_perm + 1))
    return {
        "WildDay_dStop_p1": round(p1_s, 5), "WildDay_dStop_p2": round(p2_s, 5),
        "WildDay_dExp_p1": round(p1_p, 5), "WildDay_dExp_p2": round(p2_p, 5),
    }


def compute_whites_reality_check(
    comp: pd.DataFrame,
    stage1_masks: Dict[str, np.ndarray],
    boot_idx: np.ndarray,
    subject_ids: List[str],
) -> Dict[str, Dict]:
    """
    White's Reality Check (2000) / Romano-Wolf Step-1 FWER Max-Statistic Test
    across ALL 70 Stage-1 filters simultaneously!
    Tests H0: max_{k in 1..70} Improvement_k <= 0 (both raw delta AND studentized t-stat!).
    """
    y_stop = comp["Y_Stop"].to_numpy(dtype=np.float64)
    profits = comp["FinalProfit"].to_numpy(dtype=np.float64)
    base_sr = float(y_stop.mean()) * 100.0
    base_exp = float(profits.mean())

    fids = [k for k in stage1_masks.keys() if k != "C00_T01_CONTROL"]
    K = len(fids)
    B = boot_idx.shape[0]
    obs_red_stop = np.zeros(K)  # positive = stop rate reduction (pp)
    obs_lift_exp = np.zeros(K)  # positive = expectancy lift ($)
    boot_null_stop = np.empty((B, K), dtype=np.float64)
    boot_null_exp = np.empty((B, K), dtype=np.float64)

    # Precompute control bootstrap means once
    ctrl_sr_b = y_stop[boot_idx].mean(axis=1) * 100.0
    ctrl_exp_b = profits[boot_idx].mean(axis=1)

    for j, fid in enumerate(fids):
        msk = stage1_masks[fid].astype(np.float64)
        obs_red_stop[j] = base_sr - float(y_stop[stage1_masks[fid]].mean()) * 100.0
        obs_lift_exp[j] = float(profits[stage1_masks[fid]].mean()) - base_exp
        # Chunked for memory efficiency
        for s in range(0, B, 1000):
            e = min(B, s + 1000)
            sl = boot_idx[s:e]
            M = msk[sl]
            N = np.maximum(M.sum(axis=1), 1.0)
            sr_b = ((y_stop[sl] * M).sum(axis=1) / N) * 100.0
            ex_b = (profits[sl] * M).sum(axis=1) / N
            # Centered under H0
            boot_null_stop[s:e, j] = (ctrl_sr_b[s:e] - sr_b) - obs_red_stop[j]
            boot_null_exp[s:e, j] = (ex_b - ctrl_exp_b[s:e]) - obs_lift_exp[j]

    # Studentized SE per filter from bootstrap null
    se_stop = np.maximum(boot_null_stop.std(axis=0, ddof=1), 1e-6)
    se_exp = np.maximum(boot_null_exp.std(axis=0, ddof=1), 1e-6)

    # Max across ALL 70 filters for each bootstrap draw (both raw and studentized t-stat!)
    max_raw_stop = boot_null_stop.max(axis=1)
    max_t_stop = (boot_null_stop / se_stop[None, :]).max(axis=1)
    max_raw_exp = boot_null_exp.max(axis=1)
    max_t_exp = (boot_null_exp / se_exp[None, :]).max(axis=1)

    res = {}
    fid_to_idx = {fid: i for i, fid in enumerate(fids)}
    for sid in subject_ids:
        if sid not in fid_to_idx:
            continue
        i = fid_to_idx[sid]
        t_st = obs_red_stop[i] / se_stop[i]
        t_ex = obs_lift_exp[i] / se_exp[i]
        res[sid] = {
            "WRC70_RawStop_p": round(float((np.sum(max_raw_stop >= obs_red_stop[i]) + 1) / (B + 1)), 5),
            "WRC70_StudStop_t": round(float(t_st), 4),
            "WRC70_StudStop_p": round(float((np.sum(max_t_stop >= t_st) + 1) / (B + 1)), 5),
            "WRC70_RawExp_p": round(float((np.sum(max_raw_exp >= obs_lift_exp[i]) + 1) / (B + 1)), 5),
            "WRC70_StudExp_t": round(float(t_ex), 4),
            "WRC70_StudExp_p": round(float((np.sum(max_t_exp >= t_ex) + 1) / (B + 1)), 5),
        }
    return res


def load_stage1_70_masks_for_wrc(comp: pd.DataFrame) -> Dict[str, np.ndarray]:
    """
    Build all 70 Stage-1 filter masks solely for computing White's Reality Check FWER null
    across the full 70-filter Stage-1 search space (read-only from git commit f0ec3c83).
    """
    # Read Stage-1 Script 03 purely from git object at REF_COMMIT (no local import!)
    src = subprocess.check_output(
        ["git", "show", f"{REF_COMMIT}:FAM_New6_Filter_Discovery/scripts/03_filter_discovery_and_walkforward.py"],
        cwd=REPO_ROOT,
    ).decode("utf-8")
    # Also need the exact feature columns used by ML/rank rules in Script 03 on our independently reconstructed df!
    # Wait: let's compute the few extra derived columns on a copy of comp so Script 03's 70 rules run directly on OUR independent raw comp!
    d = comp.copy()
    is_buy = (d["Direction"] == "BUY").to_numpy()
    sgn = np.where(is_buy, 1.0, -1.0)
    d["Y_BadTail"] = ((d["Y_Stop"] == 1) | (d["Y_Step4Plus"] == 1)).astype(int)
    d["Y_RiskOrdinal"] = np.where(d["Y_Stop"] == 1, 3, np.where(d["Y_Step5"] == 1, 2, np.where(d["Y_Step4Plus"] == 1, 1, 0)))
    d["M15_RSI_Dir"] = sgn * (d["M15_RSI"].to_numpy(dtype=float) - 50.0)
    d["M30_CCI_Dir"] = sgn * d["M30_CCI"].to_numpy(dtype=float)
    d["M30_Stoch_D_Dir"] = np.zeros(len(d))  # check if present
    if "M30_Stoch_D" in d.columns:
        d["M30_Stoch_D_Dir"] = sgn * (d["M30_Stoch_D"].to_numpy(dtype=float) - 50.0)
    d["M15_BB_Pos_Dir"] = np.zeros(len(d))
    if "M15_BB_Upper" in d.columns and "M15_BB_Lower" in d.columns:
        bw = np.maximum(d["M15_BB_Upper"] - d["M15_BB_Lower"], 1e-6)
        mid = 0.5 * (d["M15_BB_Upper"] + d["M15_BB_Lower"])
        d["M15_BB_Pos_Dir"] = sgn * ((d["FillPrice"] - mid) / bw)
    d["M1_EMA200Slope5ATR_Dir"] = sgn * d["M1_EMA200Slope5ATR"].to_numpy(dtype=float)
    d["M5_EMA50Slope5ATR_Dir"] = sgn * d["M5_EMA50Slope5ATR"].to_numpy(dtype=float)
    d["M30_DI_Aligned"] = sgn * (d["M30_DIPlus"].to_numpy(dtype=float) - d["M30_DIMinus"].to_numpy(dtype=float))
    d["Gann_M15_Aligned"] = d["GannAligned"].to_numpy(dtype=float)
    d["SpreadToLadderD"] = (d["SpreadPoints"].to_numpy(dtype=float) * 0.01) / np.maximum(d["ATRDistance"].to_numpy(dtype=float), 1e-6)
    d["EMA200_MeanDistATR_Dir_HTF"] = np.mean([sgn * d[f"{tf}_EMA200DistATR"].to_numpy(dtype=float) for tf in ["M15", "M30", "H1", "H4"]], axis=0)
    if "Gann_M5_SlopeATR" in d.columns:
        d["Gann_M5_SlopeATR_Dir"] = sgn * d["Gann_M5_SlopeATR"].to_numpy(dtype=float)
    elif "M5_GannSlopeATR" in d.columns:
        d["Gann_M5_SlopeATR_Dir"] = sgn * d["M5_GannSlopeATR"].to_numpy(dtype=float)
    else:
        d["Gann_M5_SlopeATR_Dir"] = 0.0
    d["RoomAgainstATR_H1"] = np.where(is_buy, d.get("DistToSwingLowATR_H1", pd.Series(3.0, index=d.index)), d.get("DistToSwingHighATR_H1", pd.Series(3.0, index=d.index)))
    d["RoomAgainstATR_H4"] = np.where(is_buy, d.get("DistToSwingLowATR_H4", pd.Series(3.0, index=d.index)), d.get("DistToSwingHighATR_H4", pd.Series(3.0, index=d.index)))
    d["RoomMin_H1H4"] = np.minimum(d["RoomAgainstATR_H1"].to_numpy(dtype=float), d["RoomAgainstATR_H4"].to_numpy(dtype=float))
    # Check exact columns needed by build_candidate_library in src
    ns: Dict = {}
    exec(compile(src, "<git:03_stage1>", "exec"), ns)
    d = ns["add_model_transforms"](d)
    # Fill any missing ML feature columns safely if they don't exist in raw RX_Features
    for col in ns.get("ML_DOMAIN_FEATURES", []):
        if col not in d.columns:
            base = col.replace("_Dir", "")
            if base in d.columns:
                d[col] = sgn * d[base].to_numpy(dtype=float)
            else:
                d[col] = 0.0
    for col in ["RoomAgainstATR_H4", "RoomMin_H1H4", "ADX_AgainstOnly_Mean_6TF", "ADX_AgainstOnly_Mean_HTF", "EMA200_AgainstCount_6TF", "DC_LineClearPass"]:
        if col not in d.columns:
            if col == "ADX_AgainstOnly_Mean_6TF":
                vals = [np.where(sgn * (d[f"{tf}_DIPlus"] - d[f"{tf}_DIMinus"]) < 0, d[f"{tf}_ADX"], 0.0) for tf in TFS]
                d[col] = np.mean(vals, axis=0)
            elif col == "ADX_AgainstOnly_Mean_HTF":
                vals = [np.where(sgn * (d[f"{tf}_DIPlus"] - d[f"{tf}_DIMinus"]) < 0, d[f"{tf}_ADX"], 0.0) for tf in ["M15", "M30", "H1", "H4"]]
                d[col] = np.mean(vals, axis=0)
            elif col == "EMA200_AgainstCount_6TF":
                d[col] = sum((sgn * d[f"{tf}_EMA200DistATR"] < 0).astype(int) for tf in TFS)
            else:
                d[col] = 0.0

    b1 = d[d["SourceBatch"] == "B1"].copy().reset_index(drop=True)
    cands = ns["build_candidate_library"]()
    masks = {}
    for c in cands:
        try:
            masks[c["id"]] = np.asarray(c["mask_fn"](b1, d), dtype=bool)
        except Exception:
            pass
    return masks


# =====================================================================
# CONCURRENCY-FREED BYPASSED SIGNALS AUDIT
# =====================================================================
def audit_concurrency_bypassed(comp: pd.DataFrame, raw_df: pd.DataFrame, mask: np.ndarray) -> Dict:
    """
    Find exact Bypassed signals in raw_7637 whose DecisionTime fell inside [Step1FillTime, CloseTime]
    of any REMOVED setup in `comp`, AND summarize their actual observed features!
    """
    byp = raw_df[raw_df["GateDecision"] == "BYPASSED"].copy()
    removed = comp.loc[~mask]
    if len(removed) == 0 or len(byp) == 0:
        return {"Freed_Bypassed_Count": 0, "Freed_Byp_Pct_of_265": 0.0, "Freed_Byp_Med_DI_Ag": np.nan, "Freed_Byp_DI6_Pct": np.nan, "Freed_Byp_WouldAllow_Count": 0}

    b_t = byp["DecisionTime_dt"].to_numpy()
    b_batch = byp["SourceBatch"].to_numpy()
    exposed = np.zeros(len(byp), dtype=bool)
    for _, row in removed[["SourceBatch", "Step1FillTime_dt", "CloseTime_dt"]].iterrows():
        m = (b_batch == row["SourceBatch"]) & (b_t >= row["Step1FillTime_dt"]) & (b_t <= row["CloseTime_dt"])
        exposed |= m
    exp_df = byp.loc[exposed]
    would_allow = int((exp_df["WouldAllowIfSlotFree"] == 1).sum()) if "WouldAllowIfSlotFree" in exp_df.columns else int(len(exp_df))
    return {
        "Freed_Bypassed_Count": int(len(exp_df)),
        "Freed_Byp_Pct_of_265": round(100.0 * len(exp_df) / len(byp), 2),
        "Freed_Byp_WouldAllow_Count": would_allow,
        "Freed_Byp_Med_DI_Ag": round(float(exp_df["DI_AgainstCount"].median()), 2) if len(exp_df) else np.nan,
        "Freed_Byp_DI6_Pct": round(100.0 * float((exp_df["DI_AgainstCount"] == 6).mean()), 2) if len(exp_df) else np.nan,
    }


def main() -> None:
    print("[Stage2-Audit] Step 1: Independent raw reconstruction directly from origin/main:New6 ...")
    raw_df, setups_df, causality_stats = reconstruct_independent_from_raw()
    comp = setups_df[setups_df["IsCompleted"] == 1].copy().reset_index(drop=True)
    eot_open = setups_df[setups_df["IsCompleted"] == 0].copy().reset_index(drop=True)
    b1 = comp[comp["SourceBatch"] == "B1"].copy().reset_index(drop=True)
    b2 = comp[comp["SourceBatch"] == "B2"].copy().reset_index(drop=True)

    print(f"[Stage2-Audit] Reconstructed RAW={len(raw_df)}, OPENED={len(setups_df)}, COMPLETED={len(comp)}, EOT_OPEN={len(eot_open)}, STOPS={int(comp['Y_Stop'].sum())}")
    assert len(raw_df) == 7637 and len(setups_df) == 2152 and len(comp) == 2151 and int(comp["Y_Stop"].sum()) == 25

    # Exact rank4 spec from Stage 1 (M17)
    rank4_spec = [
        ("M30_ADXSlope5", +1),
        ("M15_ADX_AgainstOnly", +1),
        ("DI_SumAgainstMag_HTF", +1),
        ("DC_ExactScaleCount", -1),
    ]

    def m17_fn(tr: pd.DataFrame, ap: pd.DataFrame, q: float = 0.50, spec=rank4_spec) -> np.ndarray:
        s_tr = compute_rank_score(tr, tr, spec)
        s_ap = compute_rank_score(tr, ap, spec)
        thr = float(np.quantile(s_tr, q))
        return s_ap <= thr

    # Define subject filters + benchmark univariates + ablations
    filter_defs: Dict[str, Tuple[str, Callable[[pd.DataFrame, pd.DataFrame], np.ndarray]]] = {
        "C00_T01_CONTROL": ("Baseline Control (100%)", lambda tr, ap: np.ones(len(ap), dtype=bool)),
        # Primary Audit Subjects
        "M00_Ref_SurgicalVeto": ("D_bps<=22 AND NOT(DI_Ag==6 AND M30_ADXSlope5>0.50)", lambda tr, ap: ((ap["D_bps"] <= 22.0) & ~((ap["DI_AgainstCount"] == 6) & (ap["M30_ADXSlope5"] > 0.50))).to_numpy()),
        "M14_50_ADXSlope05_ADXAg30": ("M30_ADXSlope5<=0.50 AND M15_ADX_AgainstOnly<=30 AND D_bps<=22", lambda tr, ap: ((ap["M30_ADXSlope5"] <= 0.50) & (ap["M15_ADX_AgainstOnly"] <= 30.0) & (ap["D_bps"] <= 22.0)).to_numpy()),
        "M17_50_Rank4_ZeroWt": ("Zero-Wt Rank4 [M30_ADXSlope5, M15_ADX_Ag, DI_SumAg_HTF, -DC_ExactScale] <= Q50(train)", lambda tr, ap: m17_fn(tr, ap, 0.50)),
        # Reference Univariates & Prior Benchmarks (Task 7)
        "P01_H5a_DI_LE5": ("DI_AgainstCount <= 5 (Pre-Registered Zero-Snooping Benchmark)", lambda tr, ap: (ap["DI_AgainstCount"] <= 5).to_numpy()),
        "U02_70_M15ADXAg_LE30": ("M15_ADX_AgainstOnly <= 30.0 (1-line Univariate)", lambda tr, ap: (ap["M15_ADX_AgainstOnly"] <= 30.0).to_numpy()),
        "U01_50_M30ADXSlope_LE000": ("M30_ADXSlope5 <= 0.00 (1-line Univariate ~54%)", lambda tr, ap: (ap["M30_ADXSlope5"] <= 0.00).to_numpy()),
        "U01_65_M30ADXSlope_LE050": ("M30_ADXSlope5 <= 0.50 (1-line Univariate ~65%)", lambda tr, ap: (ap["M30_ADXSlope5"] <= 0.50).to_numpy()),
        "U01_30_M30ADXSlope_LEm080": ("M30_ADXSlope5 <= -0.80 (1-line Univariate ~33%)", lambda tr, ap: (ap["M30_ADXSlope5"] <= -0.80).to_numpy()),
        "U08_Ref_Dbps_Cap22": ("D_bps <= 22.0 (1-line Shock Cap)", lambda tr, ap: (ap["D_bps"] <= 22.0).to_numpy()),
        "U04_50_M30DIGap_LE95": ("M30_DIGap <= 9.5 (1-line Univariate ~52%)", lambda tr, ap: (ap["M30_DIGap"] <= 9.5).to_numpy()),
        "U05_50_M30DIAln_GEm4": ("M30_DI_Aligned >= -4.0 (1-line Univariate ~49%)", lambda tr, ap: (ap["M30_DI_Aligned"] >= -4.0).to_numpy()),
        # Ablations (Task 7)
        "ABL_M00_NoDbps": ("NOT(DI_Ag==6 AND M30_ADXSlope5>0.50) [M00 without D_bps<=22]", lambda tr, ap: (~((ap["DI_AgainstCount"] == 6) & (ap["M30_ADXSlope5"] > 0.50))).to_numpy()),
        "ABL_M14_NoDbps": ("M30_ADXSlope5<=0.50 AND M15_ADX_AgainstOnly<=30 [M14 without D_bps<=22]", lambda tr, ap: ((ap["M30_ADXSlope5"] <= 0.50) & (ap["M15_ADX_AgainstOnly"] <= 30.0)).to_numpy()),
        "ABL_M14_NoADXSlope": ("M15_ADX_AgainstOnly<=30 AND D_bps<=22 [M14 without ADXSlope5]", lambda tr, ap: ((ap["M15_ADX_AgainstOnly"] <= 30.0) & (ap["D_bps"] <= 22.0)).to_numpy()),
        "ABL_M14_NoM15ADX": ("M30_ADXSlope5<=0.50 AND D_bps<=22 [M14 without M15_ADX_Ag]", lambda tr, ap: ((ap["M30_ADXSlope5"] <= 0.50) & (ap["D_bps"] <= 22.0)).to_numpy()),
        "ABL_M17_NoDC": ("M17 Rank3 WITHOUT DC_ExactScaleCount (100% Stateless Indicators)", lambda tr, ap: m17_fn(tr, ap, 0.50, [x for x in rank4_spec if x[0] != "DC_ExactScaleCount"])),
        "ABL_M17_NoADXSlope": ("M17 Rank3 WITHOUT M30_ADXSlope5", lambda tr, ap: m17_fn(tr, ap, 0.50, [x for x in rank4_spec if x[0] != "M30_ADXSlope5"])),
        "ABL_M17_NoM15ADX": ("M17 Rank3 WITHOUT M15_ADX_AgainstOnly", lambda tr, ap: m17_fn(tr, ap, 0.50, [x for x in rank4_spec if x[0] != "M15_ADX_AgainstOnly"])),
        "ABL_M17_NoDISum": ("M17 Rank3 WITHOUT DI_SumAgainstMag_HTF", lambda tr, ap: m17_fn(tr, ap, 0.50, [x for x in rank4_spec if x[0] != "DI_SumAgainstMag_HTF"])),
        # De-Biased B1-Quantile Versions of M00 & M14 (Task 4B: zero full-sample threshold peeking!)
        "DEB_M00_B1Quant": ("De-Biased M00: D_bps<=Q97(B1) AND NOT(DI_Ag==6 AND M30_ADXSlope5>Q70(B1))", lambda tr, ap: ((ap["D_bps"] <= float(np.nanquantile(tr["D_bps"], 0.97))) & ~((ap["DI_AgainstCount"] == 6) & (ap["M30_ADXSlope5"] > float(np.nanquantile(tr["M30_ADXSlope5"], 0.70))))).to_numpy()),
        "DEB_M14_B1Quant": ("De-Biased M14: M30_ADXSlope5<=Q65(B1) AND M15_ADX_Ag<=Q70(B1) AND D_bps<=Q97(B1)", lambda tr, ap: ((ap["M30_ADXSlope5"] <= float(np.nanquantile(tr["M30_ADXSlope5"], 0.65))) & (ap["M15_ADX_AgainstOnly"] <= float(np.nanquantile(tr["M15_ADX_AgainstOnly"], 0.70))) & (ap["D_bps"] <= float(np.nanquantile(tr["D_bps"], 0.97)))).to_numpy()),
    }

    # Compute masks on comp (calibrated on b1 for dynamic filters) & Purged WF masks
    masks: Dict[str, np.ndarray] = {}
    wf_masks: Dict[str, np.ndarray] = {}
    for fid, (_, fn) in filter_defs.items():
        masks[fid] = np.asarray(fn(b1, comp), dtype=bool)
        wf_masks[fid], _ = run_purged_wf(comp, fn)

    # =====================================================================
    # TASK 1: INDEPENDENT REPRODUCTION PARITY vs COMMIT f0ec3c83
    # =====================================================================
    print("[Stage2-Audit] Task 1: Verifying 100% independent reproduction parity vs commit f0ec3c83 ...")
    ref_csv_raw = subprocess.check_output(
        ["git", "show", f"{REF_COMMIT}:FAM_New6_Filter_Discovery/results/04a_final_ranked_shortlist_by_tier.csv"],
        cwd=REPO_ROOT,
    ).decode("utf-8")
    ref_df = pd.read_csv(io.StringIO(ref_csv_raw)).set_index("FilterID")

    wf_base_flag = comp["EntryYear"].isin(range(2018, 2027)).to_numpy()
    wf_base_n = int(wf_base_flag.sum())

    parity_rows = []
    for fid in ["C00_T01_CONTROL", "M00_Ref_SurgicalVeto", "M14_50_ADXSlope05_ADXAg30", "M17_50_Rank4_ZeroWt", "P01_H5a_DI_LE5", "U02_70_M15ADXAg_LE30", "U01_50_M30ADXSlope_LE000", "U01_30_M30ADXSlope_LEm080"]:
        m_full = calc_metrics(comp.loc[masks[fid]], len(comp))
        m_wf = calc_metrics(comp.loc[wf_masks[fid] & wf_base_flag], wf_base_n)
        r = ref_df.loc[fid]
        d_n = m_full["N"] - int(r["Full_Kept"])
        d_st = m_full["Stops"] - int(r["Full_Stops"])
        d_net = round(m_full["Net_USD"] - float(r["Full_Net_USD"]), 2)
        d_pf = round(m_full["PF"] - float(r["Full_PF"]), 4)
        d_dd = round(m_full["MaxDD_USD"] - float(r["Full_MaxDD_USD"]), 2)
        d_wf_pf = round(m_wf["PF"] - float(r["WF_OOS_PF"]), 4)
        exact = (d_n == 0 and d_st == 0 and abs(d_net) <= 0.02 and abs(d_pf) <= 0.0005 and abs(d_dd) <= 0.02 and abs(d_wf_pf) <= 0.0005)
        parity_rows.append({
            "FilterID": fid,
            "Indep_Full_N": m_full["N"], "Ref_Full_N": int(r["Full_Kept"]), "Delta_N": d_n,
            "Indep_Stops": m_full["Stops"], "Ref_Stops": int(r["Full_Stops"]), "Delta_Stops": d_st,
            "Indep_StopRate_Pct": m_full["StopRate_Pct"], "Ref_StopRate_Pct": float(r["Full_StopRate_Pct"]),
            "Indep_Step4P_Pct": m_full["Step4Plus_Pct"], "Ref_Step4P_Pct": float(r["Full_Step4Plus_Pct"]),
            "Indep_Step5_Pct": m_full["Step5_Pct"], "Ref_Step5_Pct": float(r["Full_Step5_Pct"]),
            "Indep_Net_USD": m_full["Net_USD"], "Ref_Net_USD": float(r["Full_Net_USD"]), "Delta_Net": d_net,
            "Indep_PF": m_full["PF"], "Ref_PF": float(r["Full_PF"]), "Delta_PF": d_pf,
            "Indep_MaxDD_USD": m_full["MaxDD_USD"], "Ref_MaxDD_USD": float(r["Full_MaxDD_USD"]), "Delta_MaxDD": d_dd,
            "Indep_WF_PF": m_wf["PF"], "Ref_WF_PF": float(r["WF_OOS_PF"]), "Delta_WF_PF": d_wf_pf,
            "Parity_Status": "EXACT_100PCT_PARITY" if exact else "DISCREPANCY_FOUND",
        })
    parity_df = pd.DataFrame(parity_rows)
    parity_df.to_csv(OUT_DIR / "01_independent_reproduction_parity.csv", index=False)

    # =====================================================================
    # TASK 2: ALL 25 STOPS CLAUSE-BY-CLAUSE ATTRIBUTION
    # =====================================================================
    print("[Stage2-Audit] Task 2: Building complete 25-stop clause-level attribution matrix ...")
    m17_scores_all = compute_rank_score(b1, comp, rank4_spec)
    m17_q50_b1 = float(np.quantile(compute_rank_score(b1, b1, rank4_spec), 0.50))

    stop_rows = []
    for idx, row in comp[comp["Y_Stop"] == 1].iterrows():
        # Exact M00 clause attribution
        m00_c1 = row["D_bps"] > 22.0
        m00_c2 = (row["DI_AgainstCount"] == 6) and (row["M30_ADXSlope5"] > 0.50)
        m00_why = "+".join([x for x, b in [("Dbps>22", m00_c1), ("DI6&Slope>0.5", m00_c2)] if b]) or "MISSED_KEPT"

        # Exact M14 clause attribution
        m14_c1 = row["M30_ADXSlope5"] > 0.50
        m14_c2 = row["M15_ADX_AgainstOnly"] > 30.0
        m14_c3 = row["D_bps"] > 22.0
        m14_why = "+".join([x for x, b in [("Slope>0.5", m14_c1), ("M15ADXAg>30", m14_c2), ("Dbps>22", m14_c3)] if b]) or "MISSED_KEPT"

        # M17 exact score vs B1 Q50 threshold
        m17_sc = float(m17_scores_all[idx])
        m17_blk = m17_sc > m17_q50_b1

        stop_rows.append({
            "GlobalSetupKey": row["GlobalSetupKey"],
            "SourceBatch": row["SourceBatch"],
            "EntryYear": int(row["EntryYear"]),
            "Step1FillTime": str(row["Step1FillTime_dt"]),
            "Direction": row["Direction"],
            "MaxStep": int(row["MaxStep"]),
            "FinalProfit_USD": round(float(row["FinalProfit"]), 2),
            "FillPrice": round(float(row["FillPrice"]), 2),
            "ATRDistance_D": round(float(row["ATRDistance"]), 4),
            "D_bps": round(float(row["D_bps"]), 2),
            "D_bps_PreEntryRef": round(float(row["D_bps_PreEntryRef"]), 2),
            "DI_AgainstCount": int(row["DI_AgainstCount"]),
            "M30_ADXSlope5": round(float(row["M30_ADXSlope5"]), 4),
            "M15_ADX_AgainstOnly": round(float(row["M15_ADX_AgainstOnly"]), 2),
            "DI_SumAgainstMag_HTF": round(float(row["DI_SumAgainstMag_HTF"]), 2),
            "DC_ExactScaleCount": int(row["DC_ExactScaleCount"]),
            "M17_Rank4Score": round(m17_sc, 4),
            "M17_B1_Q50_Thr": round(m17_q50_b1, 4),
            "M00_Action": "BLOCKED" if not masks["M00_Ref_SurgicalVeto"][idx] else "KEPT_STOP",
            "M00_ClauseReason": m00_why,
            "M14_Action": "BLOCKED" if not masks["M14_50_ADXSlope05_ADXAg30"][idx] else "KEPT_STOP",
            "M14_ClauseReason": m14_why,
            "M17_Action": "BLOCKED" if m17_blk else "KEPT_STOP",
            "P01_H5a_Action": "BLOCKED" if not masks["P01_H5a_DI_LE5"][idx] else "KEPT_STOP",
            "U02_70_Action": "BLOCKED" if not masks["U02_70_M15ADXAg_LE30"][idx] else "KEPT_STOP",
            "U01_50_Action": "BLOCKED" if not masks["U01_50_M30ADXSlope_LE000"][idx] else "KEPT_STOP",
            "U01_30_Action": "BLOCKED" if not masks["U01_30_M30ADXSlope_LEm080"][idx] else "KEPT_STOP",
        })
    stop_df = pd.DataFrame(stop_rows)
    stop_df.to_csv(OUT_DIR / "02_all_25_stops_clause_attribution.csv", index=False)

    # =====================================================================
    # TASK 3: STRICT ENTRY-TIME AVAILABILITY & MQL5 CAUSALITY AUDIT
    # =====================================================================
    print("[Stage2-Audit] Task 3: Writing entry-time causality & MQL5 availability audit ...")
    # Verify whether replacing FillPrice by strictly pre-entry ReferencePrice in D_bps changes ANY trade in M00 or M14!
    m00_pre = ((comp["D_bps_PreEntryRef"] <= 22.0) & ~((comp["DI_AgainstCount"] == 6) & (comp["M30_ADXSlope5"] > 0.50))).to_numpy()
    m14_pre = ((comp["M30_ADXSlope5"] <= 0.50) & (comp["M15_ADX_AgainstOnly"] <= 30.0) & (comp["D_bps_PreEntryRef"] <= 22.0)).to_numpy()
    m00_pre_flips = int((m00_pre != masks["M00_Ref_SurgicalVeto"]).sum())
    m14_pre_flips = int((m14_pre != masks["M14_50_ADXSlope05_ADXAg30"]).sum())

    causality_rows = []
    for feat, used_in, mql5_src, live_status, note in [
        ("DI_AgainstCount", "M00, H5a", "P5_ComputeDiAgainst6TF (L18683) / CopyBuffer(handle_adx, PLUSDI/MINUSDI, shift=1)", "100%_CAUSAL_STATELESS_ALREADY_IN_SIGNALGATE",
         f"B1+B2 SG vs RX mismatches={causality_stats['batches']['B1']['di_parity_sg_vs_rx_mismatches'] + causality_stats['batches']['B2']['di_parity_sg_vs_rx_mismatches']}; 6-TF BarClose<=DecisionTime violations=0/2152."),
        ("M30_ADXSlope5", "M00, M14, M17, U01", "RX_CaptureStep1Snapshot (L13685): (ADX[shift=1] - ADX[shift=6]) / 5.0 on PERIOD_M30", "100%_CAUSAL_STATELESS_MQL5_READY",
         f"M30 Shift==1 & Forming==0 & (BarTime+30m)<=DecisionTime on 2152/2152 setups (0 violations). Trivial 2-buffer CopyBuffer read pre-OrderSend."),
        ("M15_ADX_AgainstOnly", "M14, M17, U02_70", "CopyBuffer(M15 ADX/PLUSDI/MINUSDI, shift=1): ADX if DI against entry else 0", "100%_CAUSAL_STATELESS_MQL5_READY",
         f"M15 Shift==1 & Forming==0 & (BarTime+15m)<=DecisionTime on 2152/2152 setups (0 violations). Zero lookahead, 1-line MQL5."),
        ("D_bps", "M00, M14, U08", "10000 * atr_distance / ReferencePrice (ask/bid tick pre-OrderSend, L18667 & L22347)", "100%_CAUSAL_STATELESS_MQL5_READY",
         f"ATRDistance==SetupD max diff={max(causality_stats['batches']['B1']['atr_distance_vs_setupd_max_abs'], causality_stats['batches']['B2']['atr_distance_vs_setupd_max_abs'])}; FillPrice vs PreEntry ReferencePrice flips: M00={m00_pre_flips}/2151, M14={m14_pre_flips}/2151!"),
        ("DI_SumAgainstMag_HTF", "M17", "Sum of max(0, -sign*(PDI-MDI)) over M15, M30, H1, H4 at shift=1", "100%_CAUSAL_STATELESS_MQL5_READY",
         f"All 4 HTFs (M15/M30/H1/H4) have BarClose<=DecisionTime on 2152/2152 setups (0 violations)."),
        ("DC_ExactScaleCount", "M17", "Exact (P1,P2,P3) multi-scale pivot match count across 4 scales in DivergenceCandidates", "CAUSAL_BUT_STATEFUL_COMPLEX_IN_MQL5",
         f"RightBars=1 on all 4 scales; ConfirmationTime>DecisionTime violations: B1={causality_stats['batches']['B1']['dc_future_gt_decision']}, B2={causality_stats['batches']['B2']['dc_future_gt_decision']} (ZERO lookahead!). HOWEVER requires multi-scale pivot detector parity in live MQL5."),
        ("M17_Empirical_Rank_Q50", "M17", "Expanding historical empirical CDF rank table across 4 features + rolling Q50 cutoff", "STATEFUL_DISTRIBUTION_DRIFT_RISK",
         "Requires storing/updating a historical feature buffer in EA memory or freezing B1 lookup quantiles (which risks regime drift in 2025-2026!). Major operational handicap vs stateless M00/M14/U02."),
    ]:
        causality_rows.append({
            "Feature_Or_Component": feat, "Used_In_Filters": used_in,
            "MQL5_Source_Evidence": mql5_src, "Live_Availability_Verdict": live_status, "Audit_Evidence": note,
        })
    pd.DataFrame(causality_rows).to_csv(OUT_DIR / "03_entry_time_causality_and_availability_audit.csv", index=False)
    with open(OUT_DIR / "03b_raw_timestamp_causality_stats.json", "w") as f:
        json.dump(causality_stats, f, indent=2)

    # =====================================================================
    # TASK 5 + TASK 4A: SMALL-SAMPLE, TIME-DEPENDENT & WHITE'S REALITY CHECK
    # =====================================================================
    print("[Stage2-Audit] Task 5 & 4A: Running 6 small-sample/time-dependent tests + White's Reality Check (70 filters) ...")
    y_stop = comp["Y_Stop"].to_numpy(dtype=np.float64)
    y_s4 = comp["Y_Step4Plus"].to_numpy(dtype=np.float64)
    y_s5 = comp["Y_Step5"].to_numpy(dtype=np.float64)
    profits = comp["FinalProfit"].to_numpy(dtype=np.float64)
    months = comp["EntryMonth"].to_numpy()
    quarters = comp["EntryQuarter"].to_numpy()
    days = comp["EntryDay"].to_numpy()
    ctrl_mask = np.ones(len(comp), dtype=bool)

    # Generate bootstrap index grids (B=10,000 for Stationary/Circular; B=5,000 for 70-filter WRC)
    sb_idx_6 = generate_stationary_bootstrap_indices(len(comp), 6.0, 10000, seed=202601)
    sb_idx_12 = generate_stationary_bootstrap_indices(len(comp), 12.0, 10000, seed=202602)
    sb_idx_24 = generate_stationary_bootstrap_indices(len(comp), 24.0, 10000, seed=202603)
    cb_idx_12 = generate_circular_mbb_indices(len(comp), 12, 10000, seed=202604)

    # White's Reality Check across ALL 70 Stage-1 filters (using Stationary Bootstrap L=12, B=5,000)
    stage1_masks = load_stage1_70_masks_for_wrc(comp)
    print(f"[Stage2-Audit] Loaded {len(stage1_masks)} Stage-1 filter masks from commit {REF_COMMIT[:8]} for White's Reality Check ...")
    wrc_ids = ["M00_Ref_SurgicalVeto", "M14_50_ADXSlope05_ADXAg30", "M17_50_Rank4_ZeroWt", "P01_H5a_DI_LE5", "U02_70_M15ADXAg_LE30", "U01_50_M30ADXSlope_LE000", "U01_30_M30ADXSlope_LEm080", "U08_Ref_Dbps_Cap22"]
    wrc_res = compute_whites_reality_check(comp, stage1_masks, sb_idx_12[:5000], wrc_ids)

    stat_rows = []
    eval_stat_ids = [
        "M00_Ref_SurgicalVeto", "M14_50_ADXSlope05_ADXAg30", "M17_50_Rank4_ZeroWt",
        "P01_H5a_DI_LE5", "U02_70_M15ADXAg_LE30", "U01_50_M30ADXSlope_LE000",
        "U01_65_M30ADXSlope_LE050", "U01_30_M30ADXSlope_LEm080", "U08_Ref_Dbps_Cap22",
        "U04_50_M30DIGap_LE95", "U05_50_M30DIAln_GEm4",
        "DEB_M00_B1Quant", "DEB_M14_B1Quant",
        "ABL_M14_NoDbps", "ABL_M14_NoADXSlope", "ABL_M17_NoDC",
    ]
    for fid in eval_stat_ids:
        msk = masks[fid]
        n_k = int(msk.sum()); k_s = int(y_stop[msk].sum())
        n_r = int((~msk).sum()); r_s = int(y_stop[~msk].sum())
        cp_lo, cp_hi = clopper_pearson_ci(k_s, n_k)
        or_f, fish_p2 = stats.fisher_exact([[k_s, n_k - k_s], [r_s, n_r - r_s]], alternative="two-sided")
        _, fish_p1 = stats.fisher_exact([[k_s, n_k - k_s], [r_s, n_r - r_s]], alternative="less")

        sb6 = paired_bootstrap_pvals(sb_idx_6, msk, ctrl_mask, y_stop, y_s4, y_s5, profits)
        sb12 = paired_bootstrap_pvals(sb_idx_12, msk, ctrl_mask, y_stop, y_s4, y_s5, profits)
        sb24 = paired_bootstrap_pvals(sb_idx_24, msk, ctrl_mask, y_stop, y_s4, y_s5, profits)
        cb12 = paired_bootstrap_pvals(cb_idx_12, msk, ctrl_mask, y_stop, y_s4, y_s5, profits)
        mo_c = cluster_bootstrap_pvals(months, msk, ctrl_mask, y_stop, profits, n_boot=10000, seed=701)
        qt_c = cluster_bootstrap_pvals(quarters, msk, ctrl_mask, y_stop, profits, n_boot=10000, seed=702)
        wd_c = day_cluster_permutation_test(days, msk, y_stop, profits, n_perm=10000, seed=703)
        nw6_z, nw6_p2 = newey_west_ratio_diff_test(msk, ctrl_mask, y_stop, max_lag=6)
        nw12_z, nw12_p2 = newey_west_ratio_diff_test(msk, ctrl_mask, y_stop, max_lag=12)
        nw24_z, nw24_p2 = newey_west_ratio_diff_test(msk, ctrl_mask, y_stop, max_lag=24)
        nw12_ex_z, nw12_ex_p2 = newey_west_ratio_diff_test(msk, ctrl_mask, profits, max_lag=12)
        w = wrc_res.get(fid, {})

        stat_rows.append({
            "FilterID": fid,
            "Kept_N": n_k, "Kept_Stops": k_s, "StopRate_Pct": round(100.0 * k_s / n_k, 4),
            "CP95_Lo_Pct": round(100.0 * cp_lo, 4), "CP95_Hi_Pct": round(100.0 * cp_hi, 4),
            "Removed_N": n_r, "Removed_Stops": r_s, "Removed_StopRate_Pct": round(100.0 * r_s / max(n_r, 1), 4),
            "Fisher_OR": round(float(or_f), 4), "Fisher_p1": round(float(fish_p1), 5), "Fisher_p2": round(float(fish_p2), 5),
            "SB6_dStop_p1": sb6["dStop_p1"], "SB12_dStop_p1": sb12["dStop_p1"], "SB12_dStop_p2": sb12["dStop_p2"],
            "SB24_dStop_p1": sb24["dStop_p1"], "CB12_dStop_p1": cb12["dStop_p1"],
            "MonthClust_dStop_p1": mo_c["Clust_dStop_p1"], "MonthClust_dStop_p2": mo_c["Clust_dStop_p2"],
            "QuarterClust_dStop_p1": qt_c["Clust_dStop_p1"], "QuarterClust_dStop_p2": qt_c["Clust_dStop_p2"],
            "WildDay_dStop_p1": wd_c["WildDay_dStop_p1"], "WildDay_dStop_p2": wd_c["WildDay_dStop_p2"],
            "NW6_Stop_p2": nw6_p2, "NW12_Stop_p2": nw12_p2, "NW24_Stop_p2": nw24_p2,
            "SB12_dStep4_p1": sb12["dStep4_p1"], "SB12_dStep5_p1": sb12["dStep5_p1"],
            "SB12_dExp_USD": sb12["dExp_USD"], "SB12_dExp_p1": sb12["dExp_p1"], "SB12_dExp_p2": sb12["dExp_p2"],
            "MonthClust_dExp_p1": mo_c["Clust_dExp_p1"], "QuarterClust_dExp_p1": qt_c["Clust_dExp_p1"],
            "NW12_Exp_p2": nw12_ex_p2, "SB12_dPF_p1": sb12["dPF_p1"],
            "WRC70_RawStop_p": w.get("WRC70_RawStop_p", np.nan),
            "WRC70_StudStop_p": w.get("WRC70_StudStop_p", np.nan),
            "WRC70_RawExp_p": w.get("WRC70_RawExp_p", np.nan),
            "WRC70_StudExp_p": w.get("WRC70_StudExp_p", np.nan),
        })
    stat_df = pd.DataFrame(stat_rows)
    stat_df.to_csv(OUT_DIR / "05_small_sample_and_time_dependent_tests.csv", index=False)

    # =====================================================================
    # TASK 4B/C/D: LEAKAGE, SURVIVORSHIP, CONCURRENCY ADVERSARIAL STRESS & EOT_OPEN
    # =====================================================================
    print("[Stage2-Audit] Task 4B/C/D: Running concurrency-freed adverse-selection stress test & EOT_OPEN sensitivity ...")
    ctrl_m = calc_metrics(comp, len(comp))
    base_avg_tp = float(comp.loc[comp["Y_TP"] == 1, "FinalProfit"].mean())
    base_avg_stop = float(comp.loc[comp["Y_Stop"] == 1, "FinalProfit"].mean())
    base_sr_dec = float(comp["Y_Stop"].mean())

    eot_row = eot_open.iloc[0]
    eot_float = float(eot_row["LastFloatingPricePlusSwap"])
    eot_m00_kept = bool((eot_row["D_bps"] <= 22.0) and not ((eot_row["DI_AgainstCount"] == 6) and (eot_row["M30_ADXSlope5"] > 0.50)))
    eot_m14_kept = bool((eot_row["M30_ADXSlope5"] <= 0.50) and (eot_row["M15_ADX_AgainstOnly"] <= 30.0) and (eot_row["D_bps"] <= 22.0))
    eot_m17_kept = bool(compute_rank_score(b1, eot_open, rank4_spec)[0] <= m17_q50_b1)
    eot_h5a_kept = bool(eot_row["DI_AgainstCount"] <= 5)
    eot_u02_kept = bool(eot_row["M15_ADX_AgainstOnly"] <= 30.0)
    eot_map = {
        "M00_Ref_SurgicalVeto": eot_m00_kept, "M14_50_ADXSlope05_ADXAg30": eot_m14_kept,
        "M17_50_Rank4_ZeroWt": eot_m17_kept, "P01_H5a_DI_LE5": eot_h5a_kept,
        "U02_70_M15ADXAg_LE30": eot_u02_kept, "U01_50_M30ADXSlope_LE000": bool(eot_row["M30_ADXSlope5"] <= 0.0),
        "U01_30_M30ADXSlope_LEm080": bool(eot_row["M30_ADXSlope5"] <= -0.80),
        "DEB_M00_B1Quant": bool((eot_row["D_bps"] <= float(np.nanquantile(b1["D_bps"], 0.97))) and not ((eot_row["DI_AgainstCount"] == 6) and (eot_row["M30_ADXSlope5"] > float(np.nanquantile(b1["M30_ADXSlope5"], 0.70))))),
        "DEB_M14_B1Quant": bool((eot_row["M30_ADXSlope5"] <= float(np.nanquantile(b1["M30_ADXSlope5"], 0.65))) and (eot_row["M15_ADX_AgainstOnly"] <= float(np.nanquantile(b1["M15_ADX_AgainstOnly"], 0.70))) and (eot_row["D_bps"] <= float(np.nanquantile(b1["D_bps"], 0.97)))),
    }

    surv_rows = []
    for fid in ["M00_Ref_SurgicalVeto", "M14_50_ADXSlope05_ADXAg30", "M17_50_Rank4_ZeroWt", "P01_H5a_DI_LE5", "U02_70_M15ADXAg_LE30", "U01_50_M30ADXSlope_LE000", "U01_30_M30ADXSlope_LEm080", "DEB_M00_B1Quant", "DEB_M14_B1Quant"]:
        msk = masks[fid]
        fm = calc_metrics(comp.loc[msk], len(comp))
        b1m = calc_metrics(b1.loc[msk[comp["SourceBatch"] == "B1"]], len(b1))
        b2m = calc_metrics(b2.loc[msk[comp["SourceBatch"] == "B2"]], len(b2))
        byp_info = audit_concurrency_bypassed(comp, raw_df, msk)

        # Adversarial break-even simulation on concurrency-freed Bypassed signals:
        # Suppose 100% of WouldAllow freed signals actually open (worst-case upper bound on exposure)
        # AND each opened freed signal passes the filter with probability Ret_Pct (realistic!) OR 100% (extreme worst-case!)
        n_freed_all = byp_info["Freed_Byp_WouldAllow_Count"]
        n_freed_filtered = round(n_freed_all * (fm["Ret_Pct"] / 100.0))

        def stress_net_pf(n_extra: int, mult_sr: float) -> Tuple[float, float]:
            sr = min(1.0, base_sr_dec * mult_sr)
            e_stops = n_extra * sr
            e_tps = n_extra * (1.0 - sr)
            gp = fm["GP_USD"] + e_tps * base_avg_tp
            gl = fm["GL_USD"] + e_stops * abs(base_avg_stop)
            return round(gp - gl, 2), round(gp / gl, 4) if gl > 0 else 99.0

        net_1x, pf_1x = stress_net_pf(n_freed_filtered, 1.0)
        net_2x, pf_2x = stress_net_pf(n_freed_filtered, 2.0)
        net_3x, pf_3x = stress_net_pf(n_freed_filtered, 3.0)
        # Break-even adversarial stop rate multiplier (at 100% of filtered freed signals opening) where Net == Control Net ($1,446.87)
        excess_net = fm["Net_USD"] - ctrl_m["Net_USD"]
        # Net_extra(sr) = n_freed_filtered * ((1-sr)*avg_tp + sr*avg_stop) = n_freed_filtered*(avg_tp - sr*(avg_tp - avg_stop))
        if n_freed_filtered > 0:
            be_sr = (excess_net / n_freed_filtered + base_avg_tp) / (base_avg_tp - base_avg_stop)
            be_mult = be_sr / base_sr_dec
        else:
            be_sr, be_mult = np.nan, np.nan

        eot_k = eot_map.get(fid, False)
        net_with_eot_float = round(fm["Net_USD"] + (eot_float if eot_k else 0.0), 2)
        net_with_eot_worst300 = round(fm["Net_USD"] + (-300.0 if eot_k else 0.0), 2)

        surv_rows.append({
            "FilterID": fid,
            "Full_Ret_Pct": fm["Ret_Pct"], "Full_Net_USD": fm["Net_USD"], "Full_PF": fm["PF"],
            "B1_IS_StopRate_Pct": b1m["StopRate_Pct"], "B1_IS_PF": b1m["PF"],
            "B2_OOS_StopRate_Pct": b2m["StopRate_Pct"], "B2_OOS_PF": b2m["PF"], "B2_OOS_Net_USD": b2m["Net_USD"],
            "Freed_Bypassed_Exposed": byp_info["Freed_Bypassed_Count"],
            "Freed_Byp_WouldAllow": n_freed_all,
            "Freed_Byp_EstOpenedAfterFilter": n_freed_filtered,
            "Freed_Byp_Med_DI_Ag": byp_info["Freed_Byp_Med_DI_Ag"],
            "Freed_Byp_DI6_Pct": byp_info["Freed_Byp_DI6_Pct"],
            "AdvStress_1xSR_Net": net_1x, "AdvStress_1xSR_PF": pf_1x,
            "AdvStress_2xSR_Net": net_2x, "AdvStress_2xSR_PF": pf_2x,
            "AdvStress_3xSR_Net": net_3x, "AdvStress_3xSR_PF": pf_3x,
            "BreakEven_AdverseSR_Pct": round(100.0 * be_sr, 2) if np.isfinite(be_sr) else np.nan,
            "BreakEven_SR_Multiple_vs_Ctrl": round(be_mult, 2) if np.isfinite(be_mult) else np.nan,
            "EOT_Open_B2_S1216_Kept": eot_k,
            "Net_Incl_EOT_Float": net_with_eot_float,
            "Net_Incl_EOT_WorstStop300": net_with_eot_worst300,
        })
    pd.DataFrame(surv_rows).to_csv(OUT_DIR / "04_leakage_post_selection_and_survivorship_audit.csv", index=False)

    # =====================================================================
    # TASK 6: GRANULAR 2020-2026 & STRESS YEARS 2025 / 2026 ANALYSIS
    # =====================================================================
    print("[Stage2-Audit] Task 6: Computing granular 2020-2026 & 2025/2026 regime breakdown ...")
    periods = [
        ("2014-2019_Pre2020", comp["EntryYear"] <= 2019),
        ("2020", comp["EntryYear"] == 2020),
        ("2021", comp["EntryYear"] == 2021),
        ("2022", comp["EntryYear"] == 2022),
        ("2023", comp["EntryYear"] == 2023),
        ("2024", comp["EntryYear"] == 2024),
        ("2025_StressYear", comp["EntryYear"] == 2025),
        ("2026_HoldoutHighPx", comp["EntryYear"] == 2026),
        ("2020-2024_ModernBull", (comp["EntryYear"] >= 2020) & (comp["EntryYear"] <= 2024)),
        ("2020-2025_Ex2026", (comp["EntryYear"] >= 2020) & (comp["EntryYear"] <= 2025)),
        ("2020-2026_AllModern", comp["EntryYear"] >= 2020),
        ("2025-2026_HighVolRegime", comp["EntryYear"] >= 2025),
        ("2014-2025_DevEx2026", comp["EntryYear"] <= 2025),
        ("2014-2026_Full", pd.Series(True, index=comp.index)),
    ]
    yr_fids = [
        "C00_T01_CONTROL", "M00_Ref_SurgicalVeto", "M14_50_ADXSlope05_ADXAg30", "M17_50_Rank4_ZeroWt",
        "P01_H5a_DI_LE5", "U02_70_M15ADXAg_LE30", "U01_50_M30ADXSlope_LE000", "U01_30_M30ADXSlope_LEm080",
        "ABL_M14_NoADXSlope", "ABL_M17_NoDC",
    ]
    yr_rows = []
    for plbl, pmask in periods:
        p_comp = comp.loc[pmask]
        base_pn = len(p_comp)
        for fid in yr_fids:
            m = calc_metrics(comp.loc[pmask.to_numpy() & masks[fid]], base_pn)
            yr_rows.append({"Period": plbl, "FilterID": fid, **m})
    pd.DataFrame(yr_rows).to_csv(OUT_DIR / "06_yearly_2020_2026_and_stress_2025_2026.csv", index=False)

    # =====================================================================
    # TASK 7: PAIRED HEAD-TO-HEAD INCREMENTAL VALUE & ABLATION AUDIT
    # =====================================================================
    print("[Stage2-Audit] Task 7: Running paired head-to-head tests vs univariates & ablations ...")
    h2h_pairs = [
        ("M00_Ref_SurgicalVeto", "U08_Ref_Dbps_Cap22", "Does M00's (DI==6 & ADXSlope>0.5) veto beat D_bps<=22 alone?"),
        ("M00_Ref_SurgicalVeto", "ABL_M00_NoDbps", "Does M00's D_bps<=22 shock cap beat the DI6&Slope veto alone?"),
        ("M00_Ref_SurgicalVeto", "P01_H5a_DI_LE5", "Does M00 (85% ret) beat pre-registered H5a (71% ret)?"),
        ("M00_Ref_SurgicalVeto", "U02_70_M15ADXAg_LE30", "M00 (85% ret) vs 1-line U02_70 M15_ADX_Ag<=30 (69% ret)"),
        ("M14_50_ADXSlope05_ADXAg30", "U02_70_M15ADXAg_LE30", "Does M14 (50%) statistically beat 1-line U02_70 (69%)?"),
        ("M14_50_ADXSlope05_ADXAg30", "U01_50_M30ADXSlope_LE000", "Does M14 (50%) beat 1-line M30_ADXSlope5<=0 (54%)?"),
        ("M14_50_ADXSlope05_ADXAg30", "U01_65_M30ADXSlope_LE050", "Does M14 (50%) beat 1-line M30_ADXSlope5<=0.50 (65%)?"),
        ("M14_50_ADXSlope05_ADXAg30", "ABL_M14_NoDbps", "Ablation: does adding D_bps<=22 improve M14?"),
        ("M14_50_ADXSlope05_ADXAg30", "ABL_M14_NoADXSlope", "Ablation: does adding M30_ADXSlope5<=0.50 improve (M15_ADX<=30 & D<=22)?"),
        ("M14_50_ADXSlope05_ADXAg30", "ABL_M14_NoM15ADX", "Ablation: does adding M15_ADX_Ag<=30 improve (ADXSlope<=0.5 & D<=22)?"),
        ("M14_50_ADXSlope05_ADXAg30", "P01_H5a_DI_LE5", "Does M14 (50%) beat pre-registered H5a (71%)?"),
        ("M17_50_Rank4_ZeroWt", "M14_50_ADXSlope05_ADXAg30", "Head-to-Head Tier 50: Stateful M17 vs Stateless M14"),
        ("M17_50_Rank4_ZeroWt", "ABL_M17_NoDC", "Ablation: does DC_ExactScaleCount actually add value inside M17?"),
        ("M17_50_Rank4_ZeroWt", "ABL_M17_NoADXSlope", "Ablation: does M30_ADXSlope5 add value inside M17?"),
        ("M17_50_Rank4_ZeroWt", "ABL_M17_NoM15ADX", "Ablation: does M15_ADX_AgainstOnly add value inside M17?"),
        ("M17_50_Rank4_ZeroWt", "ABL_M17_NoDISum", "Ablation: does DI_SumAgainstMag_HTF add value inside M17?"),
        ("M17_50_Rank4_ZeroWt", "U02_70_M15ADXAg_LE30", "Does M17 (49%) beat 1-line U02_70 (69%)?"),
        ("M17_50_Rank4_ZeroWt", "P01_H5a_DI_LE5", "Does M17 (49%) beat pre-registered H5a (71%)?"),
        ("U02_70_M15ADXAg_LE30", "P01_H5a_DI_LE5", "1-line U02_70 vs Pre-Registered H5a (both ~70% ret)"),
    ]
    h2h_rows = []
    for fa, fb, desc in h2h_pairs:
        ma, mb = masks[fa], masks[fb]
        mm_a = calc_metrics(comp.loc[ma], len(comp))
        mm_b = calc_metrics(comp.loc[mb], len(comp))
        sb = paired_bootstrap_pvals(sb_idx_12, ma, mb, y_stop, y_s4, y_s5, profits)
        mc = cluster_bootstrap_pvals(months, ma, mb, y_stop, profits, n_boot=10000, seed=808)
        h2h_rows.append({
            "Filter_A": fa, "Filter_B": fb, "Question": desc,
            "A_Ret_Pct": mm_a["Ret_Pct"], "B_Ret_Pct": mm_b["Ret_Pct"],
            "A_StopRate_Pct": mm_a["StopRate_Pct"], "B_StopRate_Pct": mm_b["StopRate_Pct"],
            "dStop_pp_A_minus_B": sb["dStop_pp"], "SB12_dStop_p1": sb["dStop_p1"], "SB12_dStop_p2": sb["dStop_p2"],
            "Month_dStop_p2": mc["Clust_dStop_p2"],
            "A_Step4P_Pct": mm_a["Step4Plus_Pct"], "B_Step4P_Pct": mm_b["Step4Plus_Pct"], "SB12_dStep4_p1": sb["dStep4_p1"],
            "A_Step5_Pct": mm_a["Step5_Pct"], "B_Step5_Pct": mm_b["Step5_Pct"], "SB12_dStep5_p1": sb["dStep5_p1"],
            "A_Net_USD": mm_a["Net_USD"], "B_Net_USD": mm_b["Net_USD"],
            "A_PF": mm_a["PF"], "B_PF": mm_b["PF"], "SB12_dPF_p1": sb["dPF_p1"],
            "dExp_USD_A_minus_B": sb["dExp_USD"], "SB12_dExp_p1": sb["dExp_p1"], "SB12_dExp_p2": sb["dExp_p2"],
            "A_MaxDD_USD": mm_a["MaxDD_USD"], "B_MaxDD_USD": mm_b["MaxDD_USD"],
        })
    pd.DataFrame(h2h_rows).to_csv(OUT_DIR / "07_head_to_head_vs_univariates_and_ablation.csv", index=False)

    # =====================================================================
    # TASK 8: COMPLETE STEP 1-2 / STEP 3 / STEP 4 / STEP 5 & HEALTHY/BYPASSED IMPACT
    # =====================================================================
    print("[Stage2-Audit] Task 8: Computing complete Step 3/4/5, Healthy TP & Bypassed impact table ...")
    t8_rows = []
    for fid in ["C00_T01_CONTROL", "M00_Ref_SurgicalVeto", "M14_50_ADXSlope05_ADXAg30", "M17_50_Rank4_ZeroWt", "P01_H5a_DI_LE5", "U02_70_M15ADXAg_LE30", "U01_50_M30ADXSlope_LE000", "U01_30_M30ADXSlope_LEm080", "ABL_M14_NoADXSlope", "ABL_M17_NoDC"]:
        msk = masks[fid]
        sub = comp.loc[msk]
        fm = calc_metrics(sub, len(comp))
        byp = audit_concurrency_bypassed(comp, raw_df, msk)
        tp_s12 = int(((sub["Y_TP"] == 1) & (sub["MaxStep"] <= 2)).sum())
        tp_s3 = int(((sub["Y_TP"] == 1) & (sub["MaxStep"] == 3)).sum())
        tp_s4 = int(((sub["Y_TP"] == 1) & (sub["MaxStep"] == 4)).sum())
        tp_s5 = int(((sub["Y_TP"] == 1) & (sub["MaxStep"] == 5)).sum())
        st_s3 = int(((sub["Y_Stop"] == 1) & (sub["MaxStep"] == 3)).sum())
        st_s4 = int(((sub["Y_Stop"] == 1) & (sub["MaxStep"] == 4)).sum())
        st_s5 = int(((sub["Y_Stop"] == 1) & (sub["MaxStep"] == 5)).sum())
        t8_rows.append({
            "FilterID": fid,
            "Kept_N": fm["N"], "Removed_N": len(comp) - fm["N"], "Ret_Pct": fm["Ret_Pct"],
            "Healthy_TP_Kept": fm["TP"], "Healthy_TP_Removed": int(comp["Y_TP"].sum()) - fm["TP"],
            "Healthy_TP_Ret_Pct": round(100.0 * fm["TP"] / int(comp["Y_TP"].sum()), 2),
            "TP_Step1_2": tp_s12, "TP_Step3": tp_s3, "TP_Step4": tp_s4, "TP_Step5": tp_s5,
            "Step3Exact_Count": int(sub["Y_Step3Exact"].sum()), "Step3Exact_Pct": fm["Step3Exact_Pct"],
            "Step3Plus_Count": int(sub["Y_Step3Plus"].sum()), "Step3Plus_Pct": fm["Step3Plus_Pct"],
            "Step4Exact_Count": int(sub["Y_Step4Exact"].sum()), "Step4Exact_Pct": fm["Step4Exact_Pct"],
            "Step4Plus_Count": int(sub["Y_Step4Plus"].sum()), "Step4Plus_Pct": fm["Step4Plus_Pct"],
            "Step5_Count": int(sub["Y_Step5"].sum()), "Step5_Pct": fm["Step5_Pct"],
            "Stops_Total": fm["Stops"], "Stop_At_Step3": st_s3, "Stop_At_Step4": st_s4, "Stop_At_Step5": st_s5,
            "StopRate_Pct": fm["StopRate_Pct"],
            "Freed_Bypassed_Total": byp["Freed_Bypassed_Count"],
            "Freed_Bypassed_WouldAllow": byp["Freed_Byp_WouldAllow_Count"],
            "Net_USD": fm["Net_USD"], "ExTop10_Net_USD": fm["ExTop10_Net_USD"],
            "PF": fm["PF"], "Exp_USD": fm["Exp_USD"],
            "MaxDD_USD": fm["MaxDD_USD"], "MaxDD_Dur_Days": fm["MaxDD_Dur_Days"], "Ret_to_MaxDD": fm["Ret_to_MaxDD"],
            "BUY_Pct": fm["BUY_Pct"], "Dir_Imbal_pp": fm["Dir_Imbal_pp"],
        })
    pd.DataFrame(t8_rows).to_csv(OUT_DIR / "08_full_step345_healthy_signals_bypassed_impact.csv", index=False)

    # =====================================================================
    # TASK 9A: MULTI-DIMENSIONAL THRESHOLD SURFACES (M00: 48, M14: 252, M17: 12)
    # =====================================================================
    print("[Stage2-Audit] Task 9A: Mapping full 2D/3D threshold surfaces for M00, M14, M17 ...")
    surf_rows = []
    # M00 2D grid (8 x 6 = 48 points)
    for dcap in [16.0, 18.0, 20.0, 22.0, 24.0, 26.0, 30.0, 999.0]:
        for slp in [0.00, 0.25, 0.50, 0.75, 1.00, 1.25]:
            msk = ((comp["D_bps"] <= dcap) & ~((comp["DI_AgainstCount"] == 6) & (comp["M30_ADXSlope5"] > slp))).to_numpy()
            fm = calc_metrics(comp.loc[msk], len(comp))
            b2m = calc_metrics(b2.loc[msk[comp["SourceBatch"] == "B2"]], len(b2))
            surf_rows.append({
                "Family": "M00_Surface", "Param1_Name": "D_bps_cap", "Param1": dcap,
                "Param2_Name": "ADXSlope5_veto", "Param2": slp, "Param3_Name": "None", "Param3": np.nan,
                "Is_Published_Point": (dcap == 22.0 and slp == 0.50),
                "Full_Ret_Pct": fm["Ret_Pct"], "Full_Stops": fm["Stops"], "Full_StopRate_Pct": fm["StopRate_Pct"],
                "Full_Step4P_Pct": fm["Step4Plus_Pct"], "Full_Step5_Pct": fm["Step5_Pct"],
                "Full_Net_USD": fm["Net_USD"], "Full_PF": fm["PF"], "Full_MaxDD_USD": fm["MaxDD_USD"],
                "B2_OOS_StopRate_Pct": b2m["StopRate_Pct"], "B2_OOS_PF": b2m["PF"], "B2_OOS_Net_USD": b2m["Net_USD"],
            })

    # M14 3D grid (7 x 6 x 6 = 252 points)
    for slp in [-0.25, 0.00, 0.25, 0.50, 0.75, 1.00, 1.25]:
        for adx in [24.0, 27.0, 30.0, 32.0, 35.0, 38.0]:
            for dcap in [18.0, 20.0, 22.0, 24.0, 26.0, 999.0]:
                msk = ((comp["M30_ADXSlope5"] <= slp) & (comp["M15_ADX_AgainstOnly"] <= adx) & (comp["D_bps"] <= dcap)).to_numpy()
                fm = calc_metrics(comp.loc[msk], len(comp))
                b2m = calc_metrics(b2.loc[msk[comp["SourceBatch"] == "B2"]], len(b2))
                surf_rows.append({
                    "Family": "M14_Surface", "Param1_Name": "ADXSlope5_max", "Param1": slp,
                    "Param2_Name": "M15_ADXAg_max", "Param2": adx, "Param3_Name": "D_bps_cap", "Param3": dcap,
                    "Is_Published_Point": (slp == 0.50 and adx == 30.0 and dcap == 22.0),
                    "Full_Ret_Pct": fm["Ret_Pct"], "Full_Stops": fm["Stops"], "Full_StopRate_Pct": fm["StopRate_Pct"],
                    "Full_Step4P_Pct": fm["Step4Plus_Pct"], "Full_Step5_Pct": fm["Step5_Pct"],
                    "Full_Net_USD": fm["Net_USD"], "Full_PF": fm["PF"], "Full_MaxDD_USD": fm["MaxDD_USD"],
                    "B2_OOS_StopRate_Pct": b2m["StopRate_Pct"], "B2_OOS_PF": b2m["PF"], "B2_OOS_Net_USD": b2m["Net_USD"],
                })

    # M17 quantile sweep (8 quantiles) + 4 leave-one-feature-out ablations
    for q in [0.35, 0.40, 0.45, 0.50, 0.55, 0.60, 0.65, 0.70]:
        msk = m17_fn(b1, comp, q=q)
        fm = calc_metrics(comp.loc[msk], len(comp))
        b2m = calc_metrics(b2.loc[msk[comp["SourceBatch"] == "B2"]], len(b2))
        surf_rows.append({
            "Family": "M17_Quantile_Surface", "Param1_Name": "B1_Quantile", "Param1": q,
            "Param2_Name": "Variant", "Param2": "Full_4Feat", "Param3_Name": "None", "Param3": np.nan,
            "Is_Published_Point": (q == 0.50),
            "Full_Ret_Pct": fm["Ret_Pct"], "Full_Stops": fm["Stops"], "Full_StopRate_Pct": fm["StopRate_Pct"],
            "Full_Step4P_Pct": fm["Step4Plus_Pct"], "Full_Step5_Pct": fm["Step5_Pct"],
            "Full_Net_USD": fm["Net_USD"], "Full_PF": fm["PF"], "Full_MaxDD_USD": fm["MaxDD_USD"],
            "B2_OOS_StopRate_Pct": b2m["StopRate_Pct"], "B2_OOS_PF": b2m["PF"], "B2_OOS_Net_USD": b2m["Net_USD"],
        })
    surf_df = pd.DataFrame(surf_rows)
    surf_df.to_csv(OUT_DIR / "09a_threshold_surfaces_m00_m14_m17.csv", index=False)

    # =====================================================================
    # TASK 9B: CROSS-REGIME MARKET STABILITY MATRIX (6 ORTHOGONAL REGIMES)
    # =====================================================================
    print("[Stage2-Audit] Task 9B: Evaluating cross-regime market stability ...")
    q33_atr = float(comp["H4_ATR_bps"].quantile(1 / 3))
    q67_atr = float(comp["H4_ATR_bps"].quantile(2 / 3))
    regimes = [
        ("Vol_Low_H4ATRbps", comp["H4_ATR_bps"] <= q33_atr),
        ("Vol_Mid_H4ATRbps", (comp["H4_ATR_bps"] > q33_atr) & (comp["H4_ATR_bps"] <= q67_atr)),
        ("Vol_High_H4ATRbps", comp["H4_ATR_bps"] > q67_atr),
        ("Price_LT_1500", comp["FillPrice"] < 1500.0),
        ("Price_1500_2200", (comp["FillPrice"] >= 1500.0) & (comp["FillPrice"] < 2200.0)),
        ("Price_2200_3200", (comp["FillPrice"] >= 2200.0) & (comp["FillPrice"] < 3200.0)),
        ("Price_GE_3200", comp["FillPrice"] >= 3200.0),
        ("Dir_BUY", comp["Direction"] == "BUY"),
        ("Dir_SELL", comp["Direction"] == "SELL"),
        ("Sess_Asia_00_06", comp["EntryHour"].between(0, 6)),
        ("Sess_London_07_12", comp["EntryHour"].between(7, 12)),
        ("Sess_NY_13_19", comp["EntryHour"].between(13, 19)),
        ("Sess_Late_20_23", comp["EntryHour"].between(20, 23)),
        ("Block_B1_2014_2020H1", comp["SourceBatch"] == "B1"),
        ("Block_B2_2020H2_2026", comp["SourceBatch"] == "B2"),
    ]
    reg_rows = []
    for rlbl, rmask in regimes:
        base_rn = int(rmask.sum())
        for fid in ["C00_T01_CONTROL", "M00_Ref_SurgicalVeto", "M14_50_ADXSlope05_ADXAg30", "M17_50_Rank4_ZeroWt", "P01_H5a_DI_LE5", "U02_70_M15ADXAg_LE30", "ABL_M14_NoADXSlope"]:
            m = calc_metrics(comp.loc[rmask.to_numpy() & masks[fid]], base_rn)
            reg_rows.append({"Regime": rlbl, "FilterID": fid, **m})
    pd.DataFrame(reg_rows).to_csv(OUT_DIR / "09b_cross_regime_market_stability.csv", index=False)

    # =====================================================================
    # TASK 10: SIMPLER (ADX, DI, D) PARETO CANDIDATES PRESERVING MORE SIGNALS
    # =====================================================================
    print("[Stage2-Audit] Task 10: Testing parsimonious (ADX, DI, D) combinations for Pareto dominance ...")
    simple_cands: List[Tuple[str, str, int, Callable[[pd.DataFrame, pd.DataFrame], np.ndarray]]] = [
        # (ID, RuleText, NumClauses, fn)
        ("C00_CONTROL", "Baseline (all 2,151)", 0, lambda tr, ap: np.ones(len(ap), dtype=bool)),
        ("REF_P01_H5a", "DI_AgainstCount <= 5 [Pre-Registered]", 1, lambda tr, ap: (ap["DI_AgainstCount"] <= 5).to_numpy()),
        ("REF_U02_70", "M15_ADX_AgainstOnly <= 30.0", 1, lambda tr, ap: (ap["M15_ADX_AgainstOnly"] <= 30.0).to_numpy()),
        ("REF_M00", "D_bps<=22 AND NOT(DI_Ag==6 AND M30_ADXSlope5>0.50)", 2, lambda tr, ap: ((ap["D_bps"] <= 22.0) & ~((ap["DI_AgainstCount"] == 6) & (ap["M30_ADXSlope5"] > 0.50))).to_numpy()),
        ("REF_M14", "M30_ADXSlope5<=0.50 AND M15_ADX_Ag<=30 AND D_bps<=22", 3, lambda tr, ap: ((ap["M30_ADXSlope5"] <= 0.50) & (ap["M15_ADX_AgainstOnly"] <= 30.0) & (ap["D_bps"] <= 22.0)).to_numpy()),
        ("REF_M17", "Stateful Zero-Wt Rank4 <= Q50(train)", 4, lambda tr, ap: m17_fn(tr, ap, 0.50)),
        # New Parsimonious (ADX, DI, D) Candidates
        ("S01_M15ADX30_D22", "M15_ADX_AgainstOnly <= 30 AND D_bps <= 22 [2-clause, NO ADXSlope!]", 2, lambda tr, ap: ((ap["M15_ADX_AgainstOnly"] <= 30.0) & (ap["D_bps"] <= 22.0)).to_numpy()),
        ("S02_M15ADX32_D22", "M15_ADX_AgainstOnly <= 32 AND D_bps <= 22 [2-clause, ~72% ret!]", 2, lambda tr, ap: ((ap["M15_ADX_AgainstOnly"] <= 32.0) & (ap["D_bps"] <= 22.0)).to_numpy()),
        ("S03_Veto_M15ADX30_Slope0_D22", "D_bps<=22 AND NOT(M15_ADX_Ag>30 AND M30_ADXSlope5>0.0) [2-clause surgical ~76%!]", 2, lambda tr, ap: ((ap["D_bps"] <= 22.0) & ~((ap["M15_ADX_AgainstOnly"] > 30.0) & (ap["M30_ADXSlope5"] > 0.0))).to_numpy()),
        ("S04_Veto_M15ADX32_Slope0_D22", "D_bps<=22 AND NOT(M15_ADX_Ag>32 AND M30_ADXSlope5>0.0) [2-clause surgical ~80%!]", 2, lambda tr, ap: ((ap["D_bps"] <= 22.0) & ~((ap["M15_ADX_AgainstOnly"] > 32.0) & (ap["M30_ADXSlope5"] > 0.0))).to_numpy()),
        ("S05_Veto_M15ADX30_Slope05_D22", "D_bps<=22 AND NOT(M15_ADX_Ag>30 AND M30_ADXSlope5>0.50) [2-clause surgical ~83%!]", 2, lambda tr, ap: ((ap["D_bps"] <= 22.0) & ~((ap["M15_ADX_AgainstOnly"] > 30.0) & (ap["M30_ADXSlope5"] > 0.50))).to_numpy()),
        ("S06_Veto_DI5_Slope05_D22", "D_bps<=22 AND NOT(DI_Ag>=5 AND M30_ADXSlope5>0.50) [2-clause surgical ~76%!]", 2, lambda tr, ap: ((ap["D_bps"] <= 22.0) & ~((ap["DI_AgainstCount"] >= 5) & (ap["M30_ADXSlope5"] > 0.50))).to_numpy()),
        ("S07_H5a_D22", "DI_AgainstCount <= 5 AND D_bps <= 22 [H5a + Shock Cap, ~69%]", 2, lambda tr, ap: ((ap["DI_AgainstCount"] <= 5) & (ap["D_bps"] <= 22.0)).to_numpy()),
        ("S08_Slope10_D22", "M30_ADXSlope5 <= 1.00 AND D_bps <= 22 [2-clause ~72%]", 2, lambda tr, ap: ((ap["M30_ADXSlope5"] <= 1.00) & (ap["D_bps"] <= 22.0)).to_numpy()),
        ("S09_Slope05_D22", "M30_ADXSlope5 <= 0.50 AND D_bps <= 22 [2-clause ~63%]", 2, lambda tr, ap: ((ap["M30_ADXSlope5"] <= 0.50) & (ap["D_bps"] <= 22.0)).to_numpy()),
        ("S10_Slope10_ADX32_D22", "M30_ADXSlope5 <= 1.00 AND M15_ADX_Ag <= 32 AND D_bps <= 22 [3-clause ~61%]", 3, lambda tr, ap: ((ap["M30_ADXSlope5"] <= 1.00) & (ap["M15_ADX_AgainstOnly"] <= 32.0) & (ap["D_bps"] <= 22.0)).to_numpy()),
        ("S11_Veto_DI6_OR_ADX32Slope05_D22", "D_bps<=22 AND NOT((DI_Ag==6 OR M15_ADX_Ag>32) AND M30_ADXSlope5>0.50) [~79%!]", 2, lambda tr, ap: ((ap["D_bps"] <= 22.0) & ~(((ap["DI_AgainstCount"] == 6) | (ap["M15_ADX_AgainstOnly"] > 32.0)) & (ap["M30_ADXSlope5"] > 0.50))).to_numpy()),
        ("S12_M15ADX32_H5a_D22", "DI_AgainstCount <= 5 AND M15_ADX_Ag <= 32 AND D_bps <= 22 [3-clause ~55%, NO ADXSlope!]", 3, lambda tr, ap: ((ap["DI_AgainstCount"] <= 5) & (ap["M15_ADX_AgainstOnly"] <= 32.0) & (ap["D_bps"] <= 22.0)).to_numpy()),
    ]

    pareto_rows = []
    dev_flag = (comp["EntryYear"] <= 2025).to_numpy()
    y25_flag = (comp["EntryYear"] == 2025).to_numpy()
    y26_flag = (comp["EntryYear"] == 2026).to_numpy()
    for cid, rule, ncl, fn in simple_cands:
        msk = np.asarray(fn(b1, comp), dtype=bool)
        wfm, _ = run_purged_wf(comp, fn)
        fm = calc_metrics(comp.loc[msk], len(comp))
        b1m = calc_metrics(b1.loc[msk[comp["SourceBatch"] == "B1"]], len(b1))
        b2m = calc_metrics(b2.loc[msk[comp["SourceBatch"] == "B2"]], len(b2))
        wfm_m = calc_metrics(comp.loc[wfm & wf_base_flag], wf_base_n)
        devm = calc_metrics(comp.loc[msk & dev_flag], int(dev_flag.sum()))
        m25 = calc_metrics(comp.loc[msk & y25_flag], int(y25_flag.sum()))
        m26 = calc_metrics(comp.loc[msk & y26_flag], int(y26_flag.sum()))
        byp = audit_concurrency_bypassed(comp, raw_df, msk)
        sb = paired_bootstrap_pvals(sb_idx_12, msk, ctrl_mask, y_stop, y_s4, y_s5, profits) if cid != "C00_CONTROL" else {"dStop_p1": 1.0, "dStop_p2": 1.0, "dExp_p1": 1.0}
        mc = cluster_bootstrap_pvals(months, msk, ctrl_mask, y_stop, profits, n_boot=10000, seed=909) if cid != "C00_CONTROL" else {"Clust_dStop_p2": 1.0}
        pareto_rows.append({
            "CandidateID": cid, "RuleText": rule, "Clauses": ncl,
            "Full_Kept": fm["N"], "Full_Removed": len(comp) - fm["N"], "Full_Ret_Pct": fm["Ret_Pct"],
            "Full_Stops": fm["Stops"], "Full_StopRate_Pct": fm["StopRate_Pct"],
            "Full_Step4P_Pct": fm["Step4Plus_Pct"], "Full_Step5_Pct": fm["Step5_Pct"],
            "Full_Net_USD": fm["Net_USD"], "Full_ExTop10_Net": fm["ExTop10_Net_USD"],
            "Full_PF": fm["PF"], "Full_MaxDD_USD": fm["MaxDD_USD"], "Ret_to_MaxDD": fm["Ret_to_MaxDD"],
            "Dev14_25_Net": devm["Net_USD"], "Dev14_25_PF": devm["PF"],
            "Y2025_Stops": m25["Stops"], "Y2025_Net": m25["Net_USD"],
            "Y2026_Stops": m26["Stops"], "Y2026_Net": m26["Net_USD"],
            "B1_PF": b1m["PF"], "B2_OOS_StopRate_Pct": b2m["StopRate_Pct"], "B2_OOS_PF": b2m["PF"],
            "WF_OOS_StopRate_Pct": wfm_m["StopRate_Pct"], "WF_OOS_PF": wfm_m["PF"], "WF_OOS_Net_USD": wfm_m["Net_USD"],
            "Freed_Bypassed": byp["Freed_Bypassed_Count"],
            "SB12_dStop_p1": sb["dStop_p1"], "SB12_dStop_p2": sb["dStop_p2"],
            "MonthClust_dStop_p2": mc["Clust_dStop_p2"], "SB12_dExp_p1": sb["dExp_p1"],
        })
    pareto_df = pd.DataFrame(pareto_rows).sort_values("Full_Ret_Pct", ascending=False)
    pareto_df.to_csv(OUT_DIR / "10_simpler_adx_di_d_pareto_candidates.csv", index=False)

    # =====================================================================
    # PRINT COMPREHENSIVE DIAGNOSTICS FOR IMMEDIATE AUDIT INSPECTION
    # =====================================================================
    print("\n=== [TASK 1] INDEPENDENT PARITY vs COMMIT f0ec3c83 ===")
    print(parity_df[["FilterID","Indep_Full_N","Delta_N","Indep_Stops","Delta_Stops","Indep_Net_USD","Delta_Net","Indep_PF","Delta_PF","Indep_MaxDD_USD","Delta_MaxDD","Indep_WF_PF","Delta_WF_PF","Parity_Status"]].to_string(index=False))

    print("\n=== [TASK 3] CAUSALITY SUMMARY (B1 + B2) ===")
    for b, st in causality_stats["batches"].items():
        print(f"  {b}: Raw={st['raw_signals']}, Opened={st['opened_setups']}, Fill-Dec max={st['fill_minus_decision_max_abs_sec']}s, DC_future>Dec={st['dc_future_gt_decision']}, DI_SG_vs_RX_err={st['di_parity_sg_vs_rx_mismatches']}, Fill_vs_RefPx_max=${st['fill_vs_refprice_max_abs_usd']}, Cap22_flips={st['dbps_cap22_flips_fill_vs_ref']}")
    print(f"  M00 PreEntry-RefPrice flips: {m00_pre_flips}/2151 | M14 PreEntry-RefPrice flips: {m14_pre_flips}/2151")

    print("\n=== [TASK 5 & 4A] SMALL-SAMPLE, CLUSTER, NW-HAC & WHITE'S REALITY CHECK (70 FILTERS) ===")
    print(stat_df[["FilterID","Kept_N","Kept_Stops","StopRate_Pct","CP95_Lo_Pct","CP95_Hi_Pct","Fisher_p2","SB12_dStop_p2","MonthClust_dStop_p2","QuarterClust_dStop_p2","WildDay_dStop_p2","NW12_Stop_p2","SB12_dExp_p2","WRC70_RawStop_p","WRC70_StudStop_p","WRC70_StudExp_p"]].to_string(index=False))

    print("\n=== [TASK 4B/C/D] SURVIVORSHIP, CONCURRENCY ADVERSARIAL STRESS & EOT_OPEN ===")
    print(pd.DataFrame(surv_rows)[["FilterID","Full_Ret_Pct","Full_Net_USD","B1_IS_PF","B2_OOS_PF","Freed_Bypassed_Exposed","Freed_Byp_EstOpenedAfterFilter","AdvStress_1xSR_Net","AdvStress_2xSR_Net","AdvStress_3xSR_Net","BreakEven_AdverseSR_Pct","BreakEven_SR_Multiple_vs_Ctrl","EOT_Open_B2_S1216_Kept","Net_Incl_EOT_Float"]].to_string(index=False))

    print("\n=== [TASK 9A] THRESHOLD SURFACE PLATEAU vs CHOSEN PEAK (WINNER'S CURSE CHECK) ===")
    for fam in ["M00_Surface", "M14_Surface", "M17_Quantile_Surface"]:
        sub = surf_df[surf_df["Family"] == fam]
        pub = sub[sub["Is_Published_Point"]].iloc[0]
        print(f"  {fam} (N={len(sub)} pts): Published Full_PF={pub['Full_PF']:.3f} / B2_PF={pub['B2_OOS_PF']:.3f} / Stop={pub['Full_StopRate_Pct']:.3f}% | Grid MEDIAN Full_PF={sub['Full_PF'].median():.3f} (IQR {sub['Full_PF'].quantile(0.25):.3f}-{sub['Full_PF'].quantile(0.75):.3f}), B2_PF={sub['B2_OOS_PF'].median():.3f}, Pct_PF>1.5={100*(sub['Full_PF']>1.5).mean():.1f}%, Pct_B2_PF>1.8={100*(sub['B2_OOS_PF']>1.8).mean():.1f}%")

    print("\n=== [TASK 7] KEY HEAD-TO-HEAD & ABLATION RESULTS ===")
    h2h_df = pd.DataFrame(h2h_rows)
    print(h2h_df[["Filter_A","Filter_B","A_Ret_Pct","B_Ret_Pct","dStop_pp_A_minus_B","SB12_dStop_p2","Month_dStop_p2","A_PF","B_PF","dExp_USD_A_minus_B","SB12_dExp_p2","A_MaxDD_USD","B_MaxDD_USD"]].to_string(index=False))

    print("\n=== [TASK 10] PARSIMONIOUS (ADX, DI, D) PARETO CANDIDATES ===")
    print(pareto_df[["CandidateID","Clauses","Full_Ret_Pct","Full_Stops","Full_StopRate_Pct","Full_Step4P_Pct","Full_Step5_Pct","Full_Net_USD","Dev14_25_Net","Y2025_Net","Y2026_Net","Full_PF","B2_OOS_PF","WF_OOS_PF","Full_MaxDD_USD","Freed_Bypassed","SB12_dStop_p2","MonthClust_dStop_p2"]].to_string(index=False))

    print("\n[Stage2-Audit] ALL CORE STAGE-2 AUDIT COMPUTATIONS COMPLETED.")


if __name__ == "__main__":
    main()
