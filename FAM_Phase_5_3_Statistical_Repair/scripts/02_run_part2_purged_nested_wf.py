#!/usr/bin/env python3
"""
FAM Phase 5.3 — Script 02 (Part 2: Purged & Embargoed Nested Walk-Forward)
---------------------------------------------------------------------------
Re-runs all 7 Outer Folds (2019..2025, strictly within 2014-2025; ZERO 2026 leakage)
with exact timestamp control on BOTH SignalDT and CloseDT:
  1) Strict Boundary Purging: any trade opened before a split boundary (Train->Val or Val->OOS)
     whose CloseDT >= boundary is PURGED from Train/Val and audited separately.
  2) Pre-Registered Frozen Embargo: derived strictly from the real pre-OOS (2014-2018) trade
     duration distribution BEFORE inspecting any OOS year (2019-2025):
       - Empirical Pre-OOS P99 = 58.94h (2.46d), Max = 190.45h (7.94d)
       - Primary Frozen Embargo = 72 hours (3.0 calendar days, > P99)
       - Full Embargo Sensitivity audited at E = 0h (Purge-Only), 60h (ceil P99), 72h (Primary), 192h (ceil Max = 8d).
  3) Zero post-boundary PnL leakage into Train or Validation.
  4) Selection among {T01 Control, H5a, H4a} (plus individual gated tracks & Phase 5.2 family grids)
     uses ONLY admissible Purged+Embargoed Train and Validation trades, with automatic fallback to T01.
  5) Reports every Fold (2019..2025) separately + Pooled OOS + complete trade-level Purge/Embargo Audit.

NOTE: H5a and H4a evaluations are STATIC SUBSET SIMULATIONS on real MT5 T01 — NOT real MT5 executions.
"""

from __future__ import annotations

import pathlib
import numpy as np
import pandas as pd

REPO_ROOT = pathlib.Path("/home/user/FAM")
OUT_ROOT = REPO_ROOT / "FAM_Phase_5_3_Statistical_Repair"
RES_DIR = OUT_ROOT / "results"
CACHE_DIR = pathlib.Path("/tmp/fam_p53_cache")
RES_DIR.mkdir(parents=True, exist_ok=True)

OUTER_YEARS = [2019, 2020, 2021, 2022, 2023, 2024, 2025]
PRIMARY_EMBARGO_HOURS = 72.0   # Frozen from pre-OOS (2014-2018) P99 = 58.94h -> 72h (3.0 days)
SENSITIVITY_EMBARGOS = [0.0, 60.0, 72.0, 192.0]


def calc_metrics(df: pd.DataFrame) -> dict:
    n = len(df)
    if n == 0:
        return {"N": 0, "Stops": 0, "SR_Pct": np.nan, "Net_USD": 0.0, "GW": 0.0, "GL": 0.0, "PF": np.nan, "Exp_USD": np.nan}
    stops = int(df["IsStop"].sum())
    net = float(df["FinalProfit"].sum())
    gw = float(df.loc[df["FinalProfit"] > 0, "FinalProfit"].sum())
    gl = float(-df.loc[df["FinalProfit"] < 0, "FinalProfit"].sum())
    pf = (gw / gl) if gl > 0 else np.inf
    return {
        "N": n,
        "Stops": stops,
        "SR_Pct": round(100.0 * stops / n, 4),
        "Net_USD": round(net, 2),
        "GW": round(gw, 2),
        "GL": round(gl, 2),
        "PF": round(pf, 4) if np.isfinite(pf) else np.nan,
        "Exp_USD": round(net / n, 4),
    }


def mask_h5a(d: pd.DataFrame) -> pd.Series:
    return d["DI_AgainstCount"] <= 5


def mask_h4a(d: pd.DataFrame) -> pd.Series:
    return (d["RSI_M5_Slope5"] <= -1.60) | (d["Gann_M15_Aligned"] == 1)


def split_fold_purged_embargoed(
    df_all: pd.DataFrame,
    outer_year: int,
    embargo_hours: float,
    two_sided_post_embargo: bool = False,
) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame, dict, list[dict]]:
    """
    Split df_all strictly by SignalDT and CloseDT for Outer Fold `outer_year`:
      - Raw Train window : SignalDT < T_tr_end     where T_tr_end = (Y-2)-01-01 00:00:00
      - Raw Val window   : T_tr_end <= SignalDT < T_va_end  where T_va_end = Y-01-01 00:00:00
      - Outer OOS window : T_va_end <= SignalDT < T_te_end  where T_te_end = (Y+1)-01-01 00:00:00

    Purging (Zero Post-Boundary PnL Leakage):
      - Any Train trade with CloseDT >= T_tr_end is PURGED (still open at end of Train!).
      - Any Val   trade with CloseDT >= T_va_end is PURGED (still open at end of Val!).

    Embargo (Frozen E hours before OOS inspection):
      - Pre-boundary quarantine:
          Train trades with CloseDT > T_tr_end - E are EMBARGOED from Train.
          Val   trades with CloseDT > T_va_end - E are EMBARGOED from Val.
      - Optional two-sided sensitivity mode (`two_sided_post_embargo=True`):
          Also embargoes Val trades with SignalDT < T_tr_end + E and OOS trades with SignalDT < T_va_end + E.
    """
    t_tr_end = pd.Timestamp(f"{outer_year - 2}-01-01 00:00:00")
    t_va_end = pd.Timestamp(f"{outer_year}-01-01 00:00:00")
    t_te_end = pd.Timestamp(f"{outer_year + 1}-01-01 00:00:00")
    emb = pd.Timedelta(hours=embargo_hours)

    tr_raw = df_all[df_all["SignalDT"] < t_tr_end]
    va_raw = df_all[(df_all["SignalDT"] >= t_tr_end) & (df_all["SignalDT"] < t_va_end)]
    te_raw = df_all[(df_all["SignalDT"] >= t_va_end) & (df_all["SignalDT"] < t_te_end)]

    # 1) Open-at-boundary Purges
    tr_purge = tr_raw[tr_raw["CloseDT"] >= t_tr_end]
    va_purge = va_raw[va_raw["CloseDT"] >= t_va_end]
    te_cross = te_raw[te_raw["CloseDT"] >= t_te_end]  # Informational only (OOS never feeds Train/Val)

    # 2) Pre-boundary Embargo exclusions (on trades NOT already purged)
    if embargo_hours > 0:
        tr_emb = tr_raw[(tr_raw["CloseDT"] < t_tr_end) & (tr_raw["CloseDT"] > t_tr_end - emb)]
        va_emb = va_raw[(va_raw["CloseDT"] < t_va_end) & (va_raw["CloseDT"] > t_va_end - emb)]
    else:
        tr_emb = tr_raw.iloc[0:0]
        va_emb = va_raw.iloc[0:0]

    tr_clean = tr_raw[tr_raw["CloseDT"] <= t_tr_end - emb].copy()
    va_clean = va_raw[va_raw["CloseDT"] <= t_va_end - emb].copy()
    te_clean = te_raw.copy()

    va_post_emb = va_raw.iloc[0:0]
    te_post_emb = te_raw.iloc[0:0]
    if two_sided_post_embargo and embargo_hours > 0:
        va_post_emb = va_clean[va_clean["SignalDT"] < t_tr_end + emb]
        va_clean = va_clean[va_clean["SignalDT"] >= t_tr_end + emb].copy()
        te_post_emb = te_clean[te_clean["SignalDT"] < t_va_end + emb]
        te_clean = te_clean[te_clean["SignalDT"] >= t_va_end + emb].copy()

    # Strict zero-leakage assertions!
    if len(tr_clean):
        assert (tr_clean["CloseDT"] <= t_tr_end - emb).all(), "Train leakage detected!"
        assert (tr_clean["CloseDT"] < t_tr_end).all(), "Train post-boundary CloseDT leaked!"
    if len(va_clean):
        assert (va_clean["CloseDT"] <= t_va_end - emb).all(), "Val leakage detected!"
        assert (va_clean["CloseDT"] < t_va_end).all(), "Val post-boundary CloseDT leaked!"

    # Build trade-level audit log
    audit_events = []
    def _log(sub_df: pd.DataFrame, split_name: str, bnd: pd.Timestamp, action: str):
        for _, row in sub_df.iterrows():
            audit_events.append({
                "Outer_Test_Year": outer_year,
                "Embargo_Hours": embargo_hours,
                "Split_Origin": split_name,
                "Boundary_DT": str(bnd),
                "Action": action,
                "SetupID": int(row["SetupID"]),
                "SignalID": int(row["SignalID"]),
                "Direction": row["Direction"],
                "SignalDT": str(row["SignalDT"]),
                "CloseDT": str(row["CloseDT"]),
                "Duration_Hours": round(float(row["Duration_Hours"]), 3),
                "Hours_Before_Boundary_At_Close": round((bnd - row["CloseDT"]).total_seconds() / 3600.0, 3),
                "FinalEvent": row["FinalEvent_Clean"],
                "FinalProfit_USD": round(float(row["FinalProfit"]), 2),
                "H5a_Pass": int(row["DI_AgainstCount"] <= 5),
                "H4a_Pass": int((row["RSI_M5_Slope5"] <= -1.60) or (row["Gann_M15_Aligned"] == 1)),
            })

    _log(tr_purge, "Inner_Train", t_tr_end, "PURGED_OPEN_AT_TRAIN_END")
    _log(tr_emb,   "Inner_Train", t_tr_end, "EMBARGOED_TRAIN_TAIL")
    _log(va_purge, "Inner_Val",   t_va_end, "PURGED_OPEN_AT_VAL_END")
    _log(va_emb,   "Inner_Val",   t_va_end, "EMBARGOED_VAL_TAIL")
    if two_sided_post_embargo:
        _log(va_post_emb, "Inner_Val", t_tr_end, "EMBARGOED_VAL_HEAD_2SIDED")
        _log(te_post_emb, "Outer_OOS", t_va_end, "EMBARGOED_OOS_HEAD_2SIDED")

    counts = {
        "Train_Raw_N": len(tr_raw),
        "Train_Purged_Open_N": len(tr_purge),
        "Train_Embargoed_N": len(tr_emb),
        "Train_Clean_N": len(tr_clean),
        "Train_Removed_PnL_USD": round(float(tr_purge["FinalProfit"].sum() + tr_emb["FinalProfit"].sum()), 2),
        "Val_Raw_N": len(va_raw),
        "Val_Purged_Open_N": len(va_purge),
        "Val_Embargoed_N": len(va_emb),
        "Val_PostEmb_2Sided_N": len(va_post_emb),
        "Val_Clean_N": len(va_clean),
        "Val_Removed_PnL_USD": round(float(va_purge["FinalProfit"].sum() + va_emb["FinalProfit"].sum() + va_post_emb["FinalProfit"].sum()), 2),
        "OOS_Raw_N": len(te_raw),
        "OOS_Clean_N": len(te_clean),
        "OOS_CrossYearEnd_N": len(te_cross),
    }
    return tr_clean, va_clean, te_clean, counts, audit_events


def select_candidate_on_clean_splits(
    tr: pd.DataFrame,
    va: pd.DataFrame,
    candidates: list[tuple[str, callable]],
    min_retention_pct: float = 60.0,
    require_sr_nonworse: bool = True,
) -> tuple[str, callable, bool, dict]:
    """
    Strictly select among pre-registered candidates using ONLY admissible Train & Val data.
    Fallback to T01 (Control) if NO candidate satisfies all conditions in BOTH Train and Val!
    """
    m_tr0 = calc_metrics(tr)
    m_va0 = calc_metrics(va)

    best_name = "FALLBACK_T01_Control"
    best_fn = lambda d: pd.Series(True, index=d.index)
    best_val_exp = m_va0["Exp_USD"]
    best_tr_exp = m_tr0["Exp_USD"]
    fell_back = True
    eval_notes = []

    for cname, cfn in candidates:
        mtr = calc_metrics(tr[cfn(tr)])
        mva = calc_metrics(va[cfn(va)])
        ret_tr = 100.0 * mtr["N"] / max(m_tr0["N"], 1)
        ret_va = 100.0 * mva["N"] / max(m_va0["N"], 1)

        cond_ret = (ret_tr >= min_retention_pct) and (ret_va >= min_retention_pct)
        cond_exp = (mtr["Exp_USD"] > m_tr0["Exp_USD"]) and (mva["Exp_USD"] > m_va0["Exp_USD"])
        cond_sr = True if not require_sr_nonworse else ((mtr["SR_Pct"] <= m_tr0["SR_Pct"] + 1e-9) and (mva["SR_Pct"] <= m_va0["SR_Pct"] + 1e-9))
        ok = cond_ret and cond_exp and cond_sr
        eval_notes.append(f"{cname}:TrExp={mtr['Exp_USD']:+.2f}/VaExp={mva['Exp_USD']:+.2f}/OK={int(ok)}")

        if ok and mva["Exp_USD"] > best_val_exp:
            best_val_exp = mva["Exp_USD"]
            best_tr_exp = mtr["Exp_USD"]
            best_name = cname
            best_fn = cfn
            fell_back = False

    meta = {
        "T01_Train_Exp": m_tr0["Exp_USD"],
        "T01_Val_Exp": m_va0["Exp_USD"],
        "Selected_Train_Exp": best_tr_exp,
        "Selected_Val_Exp": best_val_exp,
        "Candidate_Diag": " | ".join(eval_notes),
    }
    return best_name, best_fn, fell_back, meta


def main():
    print("=== FAM Phase 5.3 Part 2: Purged & Embargoed Nested Walk-Forward (2019-2025) ===")
    m_t01 = pd.read_pickle(CACHE_DIR / "master_T01.pkl")
    t01_comp = m_t01[m_t01["IsCompleted"] == 1].copy()
    t01_dev = t01_comp[t01_comp["SignalDT"] < pd.Timestamp("2026-01-01 00:00:00")].copy()

    # 1. Empirical Pre-OOS Trade Duration Distribution (strictly BEFORE 2019-01-01 -> freezes Embargo!)
    pre_oos = t01_dev[t01_dev["CloseDT"] < pd.Timestamp("2019-01-01 00:00:00")]
    dur_rows = []
    for label, sub in [("Pre_OOS_2014_2018_FreezeBasis", pre_oos), ("All_Dev_2014_2025_AuditOnly", t01_dev)]:
        s = sub["Duration_Hours"]
        dur_rows.append({
            "Scope": label,
            "N_Completed": len(s),
            "Mean_Hours": round(float(s.mean()), 3),
            "Std_Hours": round(float(s.std(ddof=1)), 3),
            "Median_P50_Hours": round(float(s.quantile(0.50)), 3),
            "P75_Hours": round(float(s.quantile(0.75)), 3),
            "P90_Hours": round(float(s.quantile(0.90)), 3),
            "P95_Hours": round(float(s.quantile(0.95)), 3),
            "P975_Hours": round(float(s.quantile(0.975)), 3),
            "P99_Hours": round(float(s.quantile(0.99)), 3),
            "P995_Hours": round(float(s.quantile(0.995)), 3),
            "Max_P100_Hours": round(float(s.max()), 3),
            "Max_Days": round(float(s.max() / 24.0), 3),
            "Frozen_Primary_Embargo_Hours": PRIMARY_EMBARGO_HOURS,
            "Pct_Trades_Within_72h_Embargo": round(100.0 * float((s <= PRIMARY_EMBARGO_HOURS).mean()), 3),
        })
    dur_df = pd.DataFrame(dur_rows)
    dur_df.to_csv(RES_DIR / "02_trade_duration_distribution_pre_oos.csv", index=False)
    print("\n[Duration Distribution (Freeze Basis: Pre-OOS 2014-2018)]")
    print(dur_df[["Scope", "N_Completed", "Median_P50_Hours", "P95_Hours", "P99_Hours", "Max_P100_Hours", "Pct_Trades_Within_72h_Embargo"]].to_string(index=False))

    # Also verify T00 boundary-crossing audit (proves why timestamp purging is non-optional!)
    m_t00 = pd.read_pickle(CACHE_DIR / "master_T00.pkl")
    t00_comp = m_t00[m_t00["IsCompleted"] == 1]
    t00_cross = t00_comp[t00_comp["SignalDT"].dt.year != t00_comp["CloseDT"].dt.year]

    # 2. Primary Purged + Embargoed (72h) Nested WF across 4 explicit tracks:
    #    - Track 0: T01_Control (Real MT5 baseline)
    #    - Track 1: Combined_Selector_H5a_vs_H4a_vs_T01 (selects best of {H5a, H4a} on clean Train+Val, fallback T01)
    #    - Track 2: Gated_H5a_or_Fallback_T01 (H5a gated on clean Train+Val, fallback T01)
    #    - Track 3: Gated_H4a_or_Fallback_T01 (H4a gated on clean Train+Val, fallback T01)
    tracks = [
        ("T01_Control", "REAL_MT5_CONTROL", []),
        ("Nested_Select_H5a_H4a", "STATIC_SUBSET_SIMULATION_ON_T01", [("H5a_DI<=5", mask_h5a), ("H4a_CondGann16", mask_h4a)]),
        ("Gated_H5a_Only", "STATIC_SUBSET_SIMULATION_ON_T01", [("H5a_DI<=5", mask_h5a)]),
        ("Gated_H4a_Only", "STATIC_SUBSET_SIMULATION_ON_T01", [("H4a_CondGann16", mask_h4a)]),
    ]

    wf_rows = []
    primary_audit_events = []
    # Also record T00 boundary-crossing trades in audit CSV (clearly labeled Run=T00_Reference)
    for _, row in t00_cross.iterrows():
        primary_audit_events.append({
            "Run_Context": "T00_Reference_Unfiltered",
            "Outer_Test_Year": int(row["CloseDT"].year),
            "Embargo_Hours": 0.0,
            "Split_Origin": "YearEnd_Boundary_Cross",
            "Boundary_DT": f"{int(row['CloseDT'].year)}-01-01 00:00:00",
            "Action": "CROSS_YEAR_OPEN_TRADE_IN_T00",
            "SetupID": int(row["SetupID"]),
            "SignalID": int(row["SignalID"]),
            "Direction": row["Direction"],
            "SignalDT": str(row["SignalDT"]),
            "CloseDT": str(row["CloseDT"]),
            "Duration_Hours": round(float(row["Duration_Hours"]), 3),
            "Hours_Before_Boundary_At_Close": round((pd.Timestamp(f"{int(row['CloseDT'].year)}-01-01") - row["CloseDT"]).total_seconds() / 3600.0, 3),
            "FinalEvent": row["FinalEvent_Clean"],
            "FinalProfit_USD": round(float(row["FinalProfit"]), 2),
            "H5a_Pass": np.nan,
            "H4a_Pass": np.nan,
        })

    # Keep pooled OOS trade lists per track for exact pooled PF/SR/Exp reconstruction (never average fold rates!)
    pooled_oos_frames: dict[str, list[pd.DataFrame]] = {t[0]: [] for t in tracks}
    fold_fallback_counts: dict[str, int] = {t[0]: 0 for t in tracks}
    fold_beats_h0: dict[str, int] = {t[0]: 0 for t in tracks}
    fold_purged_sum = {"tr_purge": 0, "tr_emb": 0, "va_purge": 0, "va_emb": 0}

    for y in OUTER_YEARS:
        tr, va, te, cnts, events = split_fold_purged_embargoed(t01_dev, y, PRIMARY_EMBARGO_HOURS, two_sided_post_embargo=False)
        for ev in events:
            ev["Run_Context"] = "T01_Primary_Embargo_72h"
            primary_audit_events.append(ev)
        fold_purged_sum["tr_purge"] += cnts["Train_Purged_Open_N"]
        fold_purged_sum["tr_emb"] += cnts["Train_Embargoed_N"]
        fold_purged_sum["va_purge"] += cnts["Val_Purged_Open_N"]
        fold_purged_sum["va_emb"] += cnts["Val_Embargoed_N"]

        m_te0 = calc_metrics(te)

        for tname, ev_type, cands in tracks:
            if tname == "T01_Control":
                sel_name = "T01_Unchanged"
                sel_fn = lambda d: pd.Series(True, index=d.index)
                fell_back = False
                m_tr0, m_va0 = calc_metrics(tr), calc_metrics(va)
                meta = {
                    "T01_Train_Exp": m_tr0["Exp_USD"], "T01_Val_Exp": m_va0["Exp_USD"],
                    "Selected_Train_Exp": m_tr0["Exp_USD"], "Selected_Val_Exp": m_va0["Exp_USD"],
                    "Candidate_Diag": "Control_Baseline",
                }
            else:
                sel_name, sel_fn, fell_back, meta = select_candidate_on_clean_splits(
                    tr, va, cands, min_retention_pct=60.0, require_sr_nonworse=True
                )

            te_sel = te[sel_fn(te)].copy()
            pooled_oos_frames[tname].append(te_sel)
            m_te = calc_metrics(te_sel)
            if fell_back:
                fold_fallback_counts[tname] += 1
            if m_te["Net_USD"] > m_te0["Net_USD"] + 1e-9:
                fold_beats_h0[tname] += 1

            wf_rows.append({
                "Row_Type": "FOLD_OOS",
                "Track": tname,
                "Evidence_Type": ev_type,
                "Outer_Test_Year": str(y),
                "Embargo_Hours": PRIMARY_EMBARGO_HOURS,
                "Inner_Train_Window": f"2014..{y-3} (CloseDT <= {y-2}-01-01 - 72h)",
                "Inner_Val_Window": f"{y-2}..{y-1} (CloseDT <= {y}-01-01 - 72h)",
                "Train_Raw_N": cnts["Train_Raw_N"],
                "Train_Purged_Open_N": cnts["Train_Purged_Open_N"],
                "Train_Embargoed_N": cnts["Train_Embargoed_N"],
                "Train_Clean_N": cnts["Train_Clean_N"],
                "Val_Raw_N": cnts["Val_Raw_N"],
                "Val_Purged_Open_N": cnts["Val_Purged_Open_N"],
                "Val_Embargoed_N": cnts["Val_Embargoed_N"],
                "Val_Clean_N": cnts["Val_Clean_N"],
                "Selected_Rule": sel_name,
                "Fallback_To_T01": fell_back,
                "T01_Train_Exp": meta["T01_Train_Exp"],
                "T01_Val_Exp": meta["T01_Val_Exp"],
                "Selected_Train_Exp": meta["Selected_Train_Exp"],
                "Selected_Val_Exp": meta["Selected_Val_Exp"],
                "OOS_N": m_te["N"],
                "OOS_Retention_Pct": round(100.0 * m_te["N"] / max(m_te0["N"], 1), 2),
                "OOS_Stops": m_te["Stops"],
                "OOS_SR_Pct": m_te["SR_Pct"],
                "OOS_Net_USD": m_te["Net_USD"],
                "OOS_PF": m_te["PF"],
                "OOS_Exp_USD": m_te["Exp_USD"],
                "OOS_Delta_Net_vs_T01": round(m_te["Net_USD"] - m_te0["Net_USD"], 2),
                "OOS_Delta_Exp_vs_T01": round(m_te["Exp_USD"] - m_te0["Exp_USD"], 4),
                "OOS_Delta_SR_vs_T01_pp": round(m_te["SR_Pct"] - m_te0["SR_Pct"], 4),
                "Candidate_Diag": meta["Candidate_Diag"],
            })

    # Pooled OOS 2019..2025 rows (reconstructed STRICTLY from pooled trade sums!)
    t01_pooled_df = pd.concat(pooled_oos_frames["T01_Control"], ignore_index=True)
    m_p0 = calc_metrics(t01_pooled_df)
    for tname, ev_type, _ in tracks:
        p_df = pd.concat(pooled_oos_frames[tname], ignore_index=True)
        mp = calc_metrics(p_df)
        wf_rows.append({
            "Row_Type": "POOLED_OOS_2019_2025",
            "Track": tname,
            "Evidence_Type": ev_type,
            "Outer_Test_Year": "2019-2025",
            "Embargo_Hours": PRIMARY_EMBARGO_HOURS,
            "Inner_Train_Window": "Expanding 2014..(Y-3)",
            "Inner_Val_Window": "Rolling 2Y (Y-2)..(Y-1)",
            "Train_Raw_N": np.nan,
            "Train_Purged_Open_N": fold_purged_sum["tr_purge"],
            "Train_Embargoed_N": fold_purged_sum["tr_emb"],
            "Train_Clean_N": np.nan,
            "Val_Raw_N": np.nan,
            "Val_Purged_Open_N": fold_purged_sum["va_purge"],
            "Val_Embargoed_N": fold_purged_sum["va_emb"],
            "Val_Clean_N": np.nan,
            "Selected_Rule": f"BeatsT01={fold_beats_h0[tname]}/7 | Fallbacks={fold_fallback_counts[tname]}/7",
            "Fallback_To_T01": fold_fallback_counts[tname] == 7,
            "T01_Train_Exp": np.nan,
            "T01_Val_Exp": np.nan,
            "Selected_Train_Exp": np.nan,
            "Selected_Val_Exp": np.nan,
            "OOS_N": mp["N"],
            "OOS_Retention_Pct": round(100.0 * mp["N"] / max(m_p0["N"], 1), 2),
            "OOS_Stops": mp["Stops"],
            "OOS_SR_Pct": mp["SR_Pct"],
            "OOS_Net_USD": mp["Net_USD"],
            "OOS_PF": mp["PF"],
            "OOS_Exp_USD": mp["Exp_USD"],
            "OOS_Delta_Net_vs_T01": round(mp["Net_USD"] - m_p0["Net_USD"], 2),
            "OOS_Delta_Exp_vs_T01": round(mp["Exp_USD"] - m_p0["Exp_USD"], 4),
            "OOS_Delta_SR_vs_T01_pp": round(mp["SR_Pct"] - m_p0["SR_Pct"], 4),
            "Candidate_Diag": "Pooled_From_Exact_Trade_Sums",
        })

    wf_df = pd.DataFrame(wf_rows)
    wf_csv = OUT_ROOT / "FAM_Phase_5_3_WalkForward_Results.csv"
    wf_df.to_csv(wf_csv, index=False)

    # 3. Also run Embargo Sensitivity (E = 0h, 60h, 72h, 192h [Max] + 192h Two-Sided!)
    sens_rows = []
    for emb_h, two_sided, label in [
        (0.0,   False, "E00_PurgeOnly_0h"),
        (60.0,  False, "E01_PreOOS_P99_60h"),
        (72.0,  False, "E02_Primary_Frozen_72h"),
        (192.0, False, "E03_Conservative_Max_192h"),
        (72.0,  True,  "E04_TwoSided_72h"),
        (192.0, True,  "E05_TwoSided_Max_192h"),
    ]:
        for tname, _, cands in tracks:
            oos_list = []
            fb = 0
            tot_tr_rm, tot_va_rm, tot_oos_rm = 0, 0, 0
            sels = []
            for y in OUTER_YEARS:
                tr, va, te, cnts, evs = split_fold_purged_embargoed(t01_dev, y, emb_h, two_sided_post_embargo=two_sided)
                if emb_h == 192.0 and not two_sided and tname == "T01_Control":
                    for ev in evs:
                        ev["Run_Context"] = "T01_Sensitivity_MaxEmbargo_192h"
                        primary_audit_events.append(ev)
                tot_tr_rm += cnts["Train_Purged_Open_N"] + cnts["Train_Embargoed_N"]
                tot_va_rm += cnts["Val_Purged_Open_N"] + cnts["Val_Embargoed_N"] + cnts["Val_PostEmb_2Sided_N"]
                tot_oos_rm += cnts["OOS_Raw_N"] - cnts["OOS_Clean_N"]
                if tname == "T01_Control":
                    sel_name, sel_fn, fell_back = "T01", (lambda d: pd.Series(True, index=d.index)), False
                else:
                    sel_name, sel_fn, fell_back, _ = select_candidate_on_clean_splits(tr, va, cands, 60.0, True)
                if fell_back:
                    fb += 1
                sels.append(f"{y}:{sel_name[:8]}")
                oos_list.append(te[sel_fn(te)])
            mp = calc_metrics(pd.concat(oos_list, ignore_index=True))
            sens_rows.append({
                "Embargo_Config": label,
                "Embargo_Hours": emb_h,
                "Two_Sided_PostEmbargo": two_sided,
                "Track": tname,
                "Total_Train_Removed_7Folds": tot_tr_rm,
                "Total_Val_Removed_7Folds": tot_va_rm,
                "Total_OOS_Removed_7Folds": tot_oos_rm,
                "Fallbacks_of_7": fb,
                "Pooled_OOS_N": mp["N"],
                "Pooled_OOS_Stops": mp["Stops"],
                "Pooled_OOS_SR_Pct": mp["SR_Pct"],
                "Pooled_OOS_Net_USD": mp["Net_USD"],
                "Pooled_OOS_PF": mp["PF"],
                "Pooled_OOS_Exp_USD": mp["Exp_USD"],
                "Fold_Selections": " | ".join(sels),
            })

    sens_df = pd.DataFrame(sens_rows)
    sens_df.to_csv(RES_DIR / "02_wf_embargo_sensitivity.csv", index=False)

    # Save required top-level deliverable: FAM_Phase_5_3_Purge_Audit.csv
    audit_df = pd.DataFrame(primary_audit_events)
    audit_csv = OUT_ROOT / "FAM_Phase_5_3_Purge_Audit.csv"
    audit_df.to_csv(audit_csv, index=False)

    # 4. Exact Phase 5.2 Family-Grid Comparison (Unpurged P5.2 vs Purged+72h Embargoed P5.3)
    p52_wf = pd.read_csv(REPO_ROOT / "FAM_Phase_5_2_Research" / "FAM_Phase_5_2_WalkForward.csv")
    fam_grids = {
        "H4_ConditionalGann": [
            ("CondM15_RSI-1.50", lambda d: (d["RSI_M5_Slope5"] <= -1.50) | (d["Gann_M15_Aligned"] == 1)),
            ("CondM15_RSI-1.60", lambda d: (d["RSI_M5_Slope5"] <= -1.60) | (d["Gann_M15_Aligned"] == 1)),
            ("CondM15_RSI-1.80", lambda d: (d["RSI_M5_Slope5"] <= -1.80) | (d["Gann_M15_Aligned"] == 1)),
            ("CondM15_RSI-2.00", lambda d: (d["RSI_M5_Slope5"] <= -2.00) | (d["Gann_M15_Aligned"] == 1)),
            ("CondM5_RSI-1.60",  lambda d: (d["RSI_M5_Slope5"] <= -1.60) | (d["Gann_M5_Aligned"] == 1)),
        ],
        "H5_DI_EMA200": [
            ("DI<=5",             lambda d: d["DI_AgainstCount"] <= 5),
            ("DI<=4",             lambda d: d["DI_AgainstCount"] <= 4),
            ("DI<=5 & H1EMA>=-3", lambda d: (d["DI_AgainstCount"] <= 5) & (d["Dir_H1_EMA200DistATR"].isna() | (d["Dir_H1_EMA200DistATR"] >= -3.0))),
            ("DI<=5 & H1EMA>=-4", lambda d: (d["DI_AgainstCount"] <= 5) & (d["Dir_H1_EMA200DistATR"].isna() | (d["Dir_H1_EMA200DistATR"] >= -4.0))),
            ("Not(DI>=5&CntEMA)", lambda d: ~((d["DI_AgainstCount"] >= 5) & (d["CounterEMA200"] == 1))),
        ],
    }
    # Add Dir_H1_EMA200DistATR and exact Gann_M5_Aligned from *_GannSignal.csv for 100% Phase 5.2 grid parity
    dir_sign = np.where(t01_dev["Direction"].astype(str).str.upper() == "BUY", 1.0, -1.0)
    if "Dir_H1_EMA200DistATR" not in t01_dev.columns:
        t01_dev["Dir_H1_EMA200DistATR"] = dir_sign * pd.to_numeric(t01_dev["H1_EMA200DistATR"], errors="coerce")
    if "Gann_M5_Aligned" not in t01_dev.columns:
        gs_path = max((CACHE_DIR / "raw" / "T00").glob("*_GannSignal.csv"), key=lambda p: p.stat().st_size)
        gs = pd.read_csv(gs_path, sep=";")
        gs_m5 = gs[gs["Timeframe"] == "M5"].copy()
        gs_m5["Gann_M5_Aligned"] = (
            ((gs_m5["Side"] == "BUY") & (gs_m5["PrimaryFanBullish"] == 1))
            | ((gs_m5["Side"] == "SELL") & (gs_m5["PrimaryFanBullish"] == 0))
        ).astype(int)
        t01_dev = t01_dev.merge(
            gs_m5[["SignalTime", "Side", "Gann_M5_Aligned"]],
            left_on=["SignalTime", "Direction"],
            right_on=["SignalTime", "Side"],
            how="left",
        ).drop(columns=["Side"])

    cmp_rows = []
    for fam, grid in fam_grids.items():
        for y in OUTER_YEARS:
            tr, va, te, cnts, _ = split_fold_purged_embargoed(t01_dev, y, PRIMARY_EMBARGO_HOURS, False)
            # Match exact Phase 5.2 selection rule (ret>=55%, Exp>H0) on Purged+72h splits
            sel53, fn53, fb53, _ = select_candidate_on_clean_splits(tr, va, grid, min_retention_pct=55.0, require_sr_nonworse=False)
            m53 = calc_metrics(te[fn53(te)])
            r52 = p52_wf[(p52_wf["WF_Type"] == "NESTED_OUTER_OOS") & (p52_wf["Family"] == fam) & (p52_wf["Outer_Test_Year"].astype(str) == str(y))].iloc[0]
            norm52 = str(r52["Selected_Rule_On_InnerVal"]).replace("FALLBACK_H0_Control", "FALLBACK_T01_Control")
            cmp_rows.append({
                "Family": fam,
                "Outer_Test_Year": y,
                "P52_Unpurged_Selected": r52["Selected_Rule_On_InnerVal"],
                "P53_Purged72h_Selected": sel53,
                "Selection_Changed": norm52 != str(sel53),
                "P52_OOS_Net_USD": r52["OOS_Test_Net_USD"],
                "P53_OOS_Net_USD": m53["Net_USD"],
                "Delta_OOS_Net_P53_minus_P52": round(m53["Net_USD"] - float(r52["OOS_Test_Net_USD"]), 2),
                "Train_Embargoed_72h": cnts["Train_Embargoed_N"],
                "Val_Embargoed_72h": cnts["Val_Embargoed_N"],
            })
    cmp_df = pd.DataFrame(cmp_rows)
    cmp_df.to_csv(RES_DIR / "02_wf_fold_by_fold_unpurged_vs_purged.csv", index=False)

    print("\n=== PART 2: PURGED + 72h EMBARGOED NESTED WALK-FORWARD (FOLD-BY-FOLD 2019-2025) ===")
    f_only = wf_df[wf_df["Row_Type"] == "FOLD_OOS"]
    print(f_only[[
        "Track", "Outer_Test_Year", "Train_Purged_Open_N", "Train_Embargoed_N",
        "Val_Purged_Open_N", "Val_Embargoed_N", "Selected_Rule",
        "OOS_N", "OOS_Stops", "OOS_Net_USD", "OOS_Delta_Net_vs_T01"
    ]].to_string(index=False))

    print("\n=== POOLED OOS SUMMARY (2019-2025, 72h FROZEN EMBARGO) ===")
    p_only = wf_df[wf_df["Row_Type"] == "POOLED_OOS_2019_2025"]
    print(p_only[[
        "Track", "Selected_Rule", "OOS_N", "OOS_Retention_Pct",
        "OOS_Stops", "OOS_SR_Pct", "OOS_Net_USD", "OOS_PF", "OOS_Exp_USD", "OOS_Delta_Net_vs_T01"
    ]].to_string(index=False))

    print("\n=== EMBARGO SENSITIVITY (E = 0h, 60h, 72h, 192h [Max], Two-Sided 72h/192h) ===")
    print(sens_df[[
        "Embargo_Config", "Track", "Total_Train_Removed_7Folds", "Total_Val_Removed_7Folds",
        "Fallbacks_of_7", "Pooled_OOS_N", "Pooled_OOS_Stops", "Pooled_OOS_Net_USD", "Pooled_OOS_PF"
    ]].to_string(index=False))

    print(f"\nSaved {wf_csv.name} ({len(wf_df)} rows) and {audit_csv.name} ({len(audit_df)} audited boundary events)")
    print("[DONE] Script 02 finished cleanly.")


if __name__ == "__main__":
    main()
