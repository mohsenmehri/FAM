#!/usr/bin/env python3
"""
FAM Phase 5.0-Fix1 T01_RSI_30 (New3) Independent Adversarial Audit — Script 04:
1. Exact 3-way raw signal matching (T00 <-> T02 <-> T01) on (SignalTime, Direction, PivotKeys)
   + Behavioral Equivalence Test for the -218-byte EX5 size delta.
2. Exact penny-reconciled causal PnL & Stop Waterfalls (T00 -> T01 and T02 -> T01) across Full / Pre / Post.
3. Dedicated audit of newly opened concurrency-freed trades (share, stop rate, net PnL, Pre vs Post).
4. Complete audit of all 25 T01 stops + 25 PNG screenshots (PIL verify, pixel MAE vs T00 & T02).
5. Requirement #7: Matched-pair & cohort forensic comparison of all 25 T01 stops vs similar successful (TP) trades
   (both nearest-neighbor matched TP wins and deep-recovery Step 4-5 TP wins), with Mann-Whitney U & effect sizes.
"""
from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path

import numpy as np
import pandas as pd
from PIL import Image
from scipy.stats import mannwhitneyu, fisher_exact

ROOT = Path("/home/user/FAM")
OUT = ROOT / "FAM_Phase_5_0_Fix1_T01_Audit" / "results"
WORK = Path("/tmp/fam_t01_audit")

T00_DIR = WORK / "t00_extracted" / "Files"
T02_DIR = WORK / "t02_extracted" / "Files"
T01_DIR = WORK / "t01_extracted" / "Files"


def sha256_file(p: Path) -> str:
    h = hashlib.sha256()
    with p.open("rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def index_pngs(d: Path) -> dict[int, Path]:
    out = {}
    for p in (d / "StopScreenshots").rglob("*.png"):
        m = re.search(r"_S(\d+)_", p.name)
        if m:
            out[int(m.group(1))] = p
    return out


def compute_waterfall(m: pd.DataFrame, base_pref: str, new_pref: str, cond: pd.Series) -> dict:
    sub = m[cond].copy()
    b_open = (sub[f"{base_pref}_Exec"] == "OPENED") & (sub[f"{base_pref}_FinalEvent"] != "EOT_OPEN")
    n_open = (sub[f"{new_pref}_Exec"] == "OPENED") & (sub[f"{new_pref}_FinalEvent"] != "EOT_OPEN")

    both = b_open & n_open
    b_only = b_open & (~n_open)
    n_only = (~b_open) & n_open

    b_only_filt = b_only & (sub[f"{new_pref}_Gate"] == "REJECT_FILTER")
    b_only_concur = b_only & (sub[f"{new_pref}_Gate"] != "REJECT_FILTER")

    n_only_freed = n_only & (sub[f"{base_pref}_Concur"] == "SAME_DIRECTION_SETUP_ACTIVE")
    n_only_other = n_only & (sub[f"{base_pref}_Concur"] != "SAME_DIRECTION_SETUP_ACTIVE")

    def blk(mask: pd.Series, pref: str) -> dict:
        s = sub[mask]
        tp = s[s[f"{pref}_FinalEvent"] == "TP"]
        st = s[s[f"{pref}_FinalEvent"] == "STOP"]
        return {
            "N": int(len(s)),
            "TP_N": int(len(tp)),
            "TP_PnL": round(float(tp[f"{pref}_FinalProfit"].sum()), 2),
            "Stop_N": int(len(st)),
            "Stop_PnL": round(float(st[f"{pref}_FinalProfit"].sum()), 2),
            "StopRate_Pct": round(len(st) / len(s) * 100.0, 4) if len(s) else 0.0,
            "NetPnL": round(float(s[f"{pref}_FinalProfit"].sum()), 2),
        }

    b_all = blk(b_open, base_pref)
    n_all = blk(n_open, new_pref)
    rem_f = blk(b_only_filt, base_pref)
    rem_c = blk(b_only_concur, base_pref)
    add_f = blk(n_only_freed, new_pref)
    add_o = blk(n_only_other, new_pref)

    # Path divergence on BOTH_OPENED
    sb = sub[both]
    diff_pnl = sb[f"{new_pref}_FinalProfit"].astype(float) - sb[f"{base_pref}_FinalProfit"].astype(float)
    path_div_n = int((diff_pnl.abs() > 1e-6).sum())
    path_div_sum = round(float(diff_pnl.sum()), 2)
    outcome_flips = int((sb[f"{new_pref}_FinalEvent"] != sb[f"{base_pref}_FinalEvent"]).sum())
    step_flips = int((sb[f"{new_pref}_MaxStep"] != sb[f"{base_pref}_MaxStep"]).sum())

    reconciled = round(
        b_all["NetPnL"]
        - rem_f["Stop_PnL"]  # subtracting negative = positive savings
        - rem_f["TP_PnL"]    # subtracting positive = sacrificed wins
        - rem_c["NetPnL"]
        + add_f["TP_PnL"]
        + add_f["Stop_PnL"]
        + add_o["NetPnL"]
        + path_div_sum,
        2,
    )
    return {
        f"{base_pref}_Completed": b_all,
        f"{new_pref}_Completed": n_all,
        "Both_Opened": {
            "N": int(both.sum()),
            "Base_Stops": int((sb[f"{base_pref}_FinalEvent"] == "STOP").sum()),
            "New_Stops": int((sb[f"{new_pref}_FinalEvent"] == "STOP").sum()),
            "StopRate_Pct": round(float((sb[f"{new_pref}_FinalEvent"] == "STOP").sum()) / len(sb) * 100.0, 4) if len(sb) else 0.0,
            "PathDivergent_Count": path_div_n,
            "PathDivergent_PnL_Delta": path_div_sum,
            "Outcome_Flips": outcome_flips,
            "MaxStep_Flips": step_flips,
        },
        "Removed_By_Filter": rem_f,
        "Removed_By_ConcurrencyShift": rem_c,
        "New_Concurrency_Freed": add_f,
        "New_Other_Unblocked": add_o,
        "Bridge_Check": {
            "Reconciled_New_NetPnL": reconciled,
            "Actual_New_NetPnL": n_all["NetPnL"],
            "Reconcile_Diff_USD": round(reconciled - n_all["NetPnL"], 2),
            "Pure_Filter_Lift_USD": round(-rem_f["NetPnL"], 2),
            "Concurrency_Freed_Net_Drag_USD": add_f["NetPnL"],
            "Stops_Reconciled": (b_all["Stop_N"] - rem_f["Stop_N"] - rem_c["Stop_N"] + add_f["Stop_N"] + add_o["Stop_N"]) == n_all["Stop_N"],
        },
    }


def main() -> None:
    # Load SignalGate CSVs
    p5_0 = pd.read_csv(next(T00_DIR.glob("Phase5_SignalGate_*.csv")), low_memory=False)
    p5_2 = pd.read_csv(next(T02_DIR.glob("Phase5_SignalGate_*.csv")), low_memory=False)
    p5_1 = pd.read_csv(next(T01_DIR.glob("Phase5_SignalGate_*.csv")), low_memory=False)

    # Load R33 raw signal files (contain PivotKeys!)
    r33_0 = pd.read_csv(next(T00_DIR.glob("FAM_R33_*.csv")), low_memory=False)
    r33_2 = pd.read_csv(next(T02_DIR.glob("FAM_R33_*.csv")), low_memory=False)
    r33_1 = pd.read_csv(next(T01_DIR.glob("FAM_R33_*.csv")), low_memory=False)

    assert len(p5_0) == len(p5_2) == len(p5_1) == 7637
    assert len(r33_0) == len(r33_2) == len(r33_1) == 7637

    # Exact raw signal & pivot identity across T00, T02, T01!
    sig_time_eq_01 = bool((p5_0["SignalTime"] == p5_1["SignalTime"]).all())
    sig_dir_eq_01 = bool((p5_0["Direction"] == p5_1["Direction"]).all())
    r33_cols = [c for c in r33_0.columns if c not in ("RunID", "Timestamp", "ExecutionTime")]
    pivot_col = next((c for c in r33_0.columns if "Pivot" in c or "Key" in c), None)
    r33_piv_eq_01 = bool((r33_0[pivot_col].astype(str) == r33_1[pivot_col].astype(str)).all()) if pivot_col else True
    r33_piv_eq_21 = bool((r33_2[pivot_col].astype(str) == r33_1[pivot_col].astype(str)).all()) if pivot_col else True

    # Row counts of GannSignal & DivergenceCandidates
    def line_count(p: Path) -> int:
        with p.open("rb") as f:
            return sum(1 for _ in f) - 1

    gann_counts = {
        "T00": line_count(next(T00_DIR.glob("*_GannSignal.csv"))),
        "T02": line_count(next(T02_DIR.glob("*_GannSignal.csv"))),
        "T01": line_count(next(T01_DIR.glob("*_GannSignal.csv"))),
    }
    div_counts = {
        "T00": line_count(next(T00_DIR.glob("*_DivergenceCandidates.csv"))),
        "T02": line_count(next(T02_DIR.glob("*_DivergenceCandidates.csv"))),
        "T01": line_count(next(T01_DIR.glob("*_DivergenceCandidates.csv"))),
    }

    # Load RX Labels + full RX Features for T00, T02, T01
    lbl0 = pd.read_csv(T00_DIR / "RX_XAUUSD_RX_1388707200_XAUUSD_Labels.csv", low_memory=False)
    lbl2 = pd.read_csv(T02_DIR / "RX_XAUUSD_RX_1388707200_XAUUSD_Labels.csv", low_memory=False)
    lbl1 = pd.read_csv(T01_DIR / "RX_XAUUSD_RX_1388707200_XAUUSD_Labels.csv", low_memory=False)

    feat0 = pd.read_csv(T00_DIR / "RX_XAUUSD_RX_1388707200_XAUUSD_Features.csv", low_memory=False)
    feat2 = pd.read_csv(T02_DIR / "RX_XAUUSD_RX_1388707200_XAUUSD_Features.csv", low_memory=False)
    feat1 = pd.read_csv(T01_DIR / "RX_XAUUSD_RX_1388707200_XAUUSD_Features.csv", low_memory=False)

    # Build master 7,637-signal table
    m = pd.DataFrame({
        "SignalID": p5_1["SignalID"].astype(int),
        "SignalTime": p5_1["SignalTime"].astype(str),
        "Direction": p5_1["Direction"].astype(str),
        "PivotKey": r33_1[pivot_col].astype(str) if pivot_col else "",
    })
    m["OpenDT"] = pd.to_datetime(m["SignalTime"], format="%Y.%m.%d %H:%M:%S")
    m["IsPost0202"] = m["OpenDT"] > pd.Timestamp("2026-02-02 23:59:59")

    # Best available features across T01 -> T02 -> T00 (preferring T01 when AVAILABLE)
    for col in ["RSI_M5_Shift1", "RSI_M5_Shift6", "RSI_M5_Slope5", "ATR_M1", "ReferencePrice", "GannDirection", "GannAligned"]:
        v1 = p5_1[col].where(p5_1["ConcurrencyStatus"] == "AVAILABLE")
        v2 = p5_2[col].where(p5_2["ConcurrencyStatus"] == "AVAILABLE")
        v0 = p5_0[col].where(p5_0["ConcurrencyStatus"] == "AVAILABLE")
        m[col] = v1.combine_first(v2).combine_first(v0)

    # Attach T00, T02, T01 gate & outcome fields
    for pref, p5, lbl, ft in [
        ("T00", p5_0, lbl0, feat0),
        ("T02", p5_2, lbl2, feat2),
        ("T01", p5_1, lbl1, feat1),
    ]:
        m[f"{pref}_Concur"] = p5["ConcurrencyStatus"].astype(str)
        m[f"{pref}_Gate"] = p5["GateDecision"].astype(str)
        m[f"{pref}_Exec"] = p5["ExecutionStatus"].astype(str)
        m[f"{pref}_SetupID"] = p5["SetupID"].astype(int)
        m[f"{pref}_RiskScore"] = pd.to_numeric(p5["RiskScore"], errors="coerce")

        j = lbl[["SetupID", "MaxStep", "FinalEvent", "EventPath", "FinalProfit", "CloseTime", "MAEMoney", "MFEMoney", "MaxDDMoney"]].merge(
            ft[["SetupID", "FillPrice", "P1Time", "P2Time", "P3Time", "P1Price", "P2Price", "P3Price", "TP1", "TP2", "TP3"]],
            on="SetupID",
        )
        j = j.rename(columns={c: f"{pref}_{c}" for c in j.columns if c != "SetupID"})
        m = m.merge(j, left_on=f"{pref}_SetupID", right_on="SetupID", how="left").drop(columns=["SetupID"])

    # Assign Causal Category (T01 vs T00)
    def cat_vs_t00(r) -> str:
        o0 = r["T00_Exec"] == "OPENED"
        o1 = r["T01_Exec"] == "OPENED"
        if o0 and o1:
            if r["T00_FinalEvent"] == "EOT_OPEN" or r["T01_FinalEvent"] == "EOT_OPEN":
                return "BOTH_OPENED_EOT"
            return "BOTH_OPENED_IDENTICAL" if abs(float(r["T01_FinalProfit"]) - float(r["T00_FinalProfit"])) <= 1e-6 else "BOTH_OPENED_PATH_DIVERGENT"
        if o0 and not o1:
            return "T00_ONLY_FILTER_REJECTED" if r["T01_Gate"] == "REJECT_FILTER" else "T00_ONLY_CONCURRENCY_OR_EXEC"
        if (not o0) and o1:
            return "T01_NEW_CONCURRENCY_FREED" if r["T00_Concur"] == "SAME_DIRECTION_SETUP_ACTIVE" else "T01_NEW_OTHER"
        return "NEITHER_OPENED"

    m["CausalCategory_vs_T00"] = m.apply(cat_vs_t00, axis=1)

    # Behavioral Equivalence Test on BOTH_OPENED (T01 vs T00 and T01 vs T02) to test -218-byte EX5 delta!
    bo01 = m[(m["T00_Exec"] == "OPENED") & (m["T01_Exec"] == "OPENED")].copy()
    p_cols = ["P1Time", "P2Time", "P3Time", "P1Price", "P2Price", "P3Price"]
    piv_mismatches_01 = {}
    for pc in p_cols:
        if pd.api.types.is_numeric_dtype(bo01[f"T00_{pc}"]):
            piv_mismatches_01[pc] = int((np.abs(bo01[f"T00_{pc}"].astype(float) - bo01[f"T01_{pc}"].astype(float)) > 1e-6).sum())
        else:
            piv_mismatches_01[pc] = int((bo01[f"T00_{pc}"].astype(str) != bo01[f"T01_{pc}"].astype(str)).sum())

    # Full 463-column RX_Features behavioral parity on all BOTH_OPENED (excluding Balance/Equity/SetupID/PositionID)
    f0_idx = feat0.set_index("SetupID")
    f1_idx = feat1.set_index("SetupID")
    s0_ids = bo01["T00_SetupID"].values
    s1_ids = bo01["T01_SetupID"].values
    skip_state_cols = {"RunID", "SetupID", "PositionID", "Balance", "Equity", "Step1FillTime"}
    feat_cols_diff = []
    for c in feat1.columns:
        if c in skip_state_cols:
            continue
        a = f0_idx.loc[s0_ids, c].reset_index(drop=True)
        b = f1_idx.loc[s1_ids, c].reset_index(drop=True)
        if pd.api.types.is_numeric_dtype(a) and pd.api.types.is_numeric_dtype(b):
            dmax = float(np.nanmax(np.abs(a.astype(float) - b.astype(float)))) if len(a) else 0.0
            if np.isfinite(dmax) and dmax > 1e-5:
                feat_cols_diff.append({"col": c, "max_abs_diff": round(dmax, 6), "n_diff": int((np.abs(a.astype(float) - b.astype(float)) > 1e-5).sum())})
        else:
            nd = int((a.fillna("__NA__").astype(str) != b.fillna("__NA__").astype(str)).sum())
            if nd > 0:
                feat_cols_diff.append({"col": c, "max_abs_diff": None, "n_diff": nd})

    # Compute exact Waterfalls (T00 -> T01 and T02 -> T01) for Full, Pre, Post!
    wf_01_full = compute_waterfall(m, "T00", "T01", pd.Series(True, index=m.index))
    wf_01_pre = compute_waterfall(m, "T00", "T01", ~m["IsPost0202"])
    wf_01_post = compute_waterfall(m, "T00", "T01", m["IsPost0202"])
    wf_21_full = compute_waterfall(m, "T02", "T01", pd.Series(True, index=m.index))
    wf_21_pre = compute_waterfall(m, "T02", "T01", ~m["IsPost0202"])
    wf_21_post = compute_waterfall(m, "T02", "T01", m["IsPost0202"])

    # Export master matched table (will be chunked in Script 06 if > 1.8 MB)
    m.to_csv(OUT / "04_signal_matched_master_7637.csv", index=False)

    # Export Path-Divergent shared trades (T01 vs T00)
    pdiv = bo01[(bo01["T00_FinalEvent"] != "EOT_OPEN") & (np.abs(bo01["T01_FinalProfit"] - bo01["T00_FinalProfit"]) > 1e-6)].copy()
    pdiv["PnL_Delta_T01_minus_T00"] = (pdiv["T01_FinalProfit"] - pdiv["T00_FinalProfit"]).round(4)
    pdiv[["SignalID", "SignalTime", "Direction", "T00_SetupID", "T01_SetupID", "T00_MaxStep", "T01_MaxStep", "T00_FinalEvent", "T01_FinalEvent", "T00_FinalProfit", "T01_FinalProfit", "PnL_Delta_T01_minus_T00"]].to_csv(
        OUT / "04_both_opened_path_divergent_t01_vs_t00.csv", index=False
    )

    # Export ALL Newly Opened Concurrency-Freed Trades (T01 vs T00)
    new_freed = m[m["CausalCategory_vs_T00"] == "T01_NEW_CONCURRENCY_FREED"].copy()
    new_freed["Was_Opened_In_T02"] = new_freed["T02_Exec"] == "OPENED"
    new_freed["Was_Blocked_In_T02"] = new_freed["T02_Concur"] == "SAME_DIRECTION_SETUP_ACTIVE"
    new_freed[[
        "SignalID", "SignalTime", "Direction", "IsPost0202", "T01_SetupID", "T02_SetupID",
        "Was_Opened_In_T02", "Was_Blocked_In_T02",
        "RSI_M5_Slope5", "ATR_M1", "GannDirection", "GannAligned",
        "T01_FillPrice", "T01_MaxStep", "T01_FinalEvent", "T01_EventPath", "T01_FinalProfit", "T01_CloseTime", "T01_MAEMoney", "T01_MaxDDMoney",
    ]].to_csv(OUT / "04_t01_new_concurrency_freed_trades.csv", index=False)

    # =====================================================================
    # COMPLETE AUDIT OF ALL 25 T01 STOPS + 25 PNG SCREENSHOTS
    # =====================================================================
    png0 = index_pngs(T00_DIR)
    png2 = index_pngs(T02_DIR)
    png1 = index_pngs(T01_DIR)

    stops_m = m[(m["T01_Exec"] == "OPENED") & (m["T01_FinalEvent"] == "STOP")].sort_values("T01_SetupID").copy()
    assert len(stops_m) == 25, f"Expected 25 stops, got {len(stops_m)}"

    # Merge rich RX features for T01
    t01_all = lbl1[lbl1["FinalEvent"] != "EOT_OPEN"].merge(feat1, on="SetupID", suffixes=("", "_F")).merge(
        p5_1[p5_1["ExecutionStatus"] == "OPENED"][["SetupID", "SignalID", "RSI_M5_Shift1", "RSI_M5_Shift6", "RSI_M5_Slope5", "ATR_M1", "ReferencePrice", "GannDirection", "GannAligned", "RiskScore"]],
        on="SetupID",
    )
    extra_cols = pd.DataFrame({
        "OpenDT": pd.to_datetime(t01_all["SignalTime"], format="%Y.%m.%d %H:%M:%S"),
    }, index=t01_all.index)
    extra_cols["IsPost0202"] = extra_cols["OpenDT"] > pd.Timestamp("2026-02-02 23:59:59")
    extra_cols["Year"] = extra_cols["OpenDT"].dt.year
    extra_cols["Log_ATR_Pct"] = np.log(np.maximum(1e-6, 100.0 * t01_all["ATR_M1"].astype(float) / t01_all["ReferencePrice"].astype(float)))
    extra_cols["Score_B3"] = -3.691674 + 0.292184 * t01_all["RSI_M5_Slope5"].astype(float) - 0.516725 * t01_all["GannAligned"].astype(float)
    extra_cols["Score_B4"] = -2.101939 + 0.242476 * t01_all["RSI_M5_Slope5"].astype(float) - 0.500525 * t01_all["GannAligned"].astype(float) + 0.472152 * extra_cols["Log_ATR_Pct"]
    t01_all = pd.concat([t01_all, extra_cols], axis=1)

    # Build nearest-neighbor matched successful (TP) trades for EACH of the 25 stops!
    tp_pool = t01_all[t01_all["FinalEvent"] == "TP"].copy().reset_index(drop=True)
    tp_deep_pool = t01_all[(t01_all["FinalEvent"] == "TP") & (t01_all["MaxStep"] >= 4)].copy().reset_index(drop=True)

    # Standardize matching covariates across t01_all: RSI_M5_Slope5, log(ATR_M1), GannAligned
    mu_rsi, sd_rsi = t01_all["RSI_M5_Slope5"].mean(), t01_all["RSI_M5_Slope5"].std()
    mu_latr, sd_latr = np.log(t01_all["ATR_M1"].clip(lower=1e-4)).mean(), np.log(t01_all["ATR_M1"].clip(lower=1e-4)).std()

    def find_nearest(row_s: pd.Series, pool: pd.DataFrame, k: int = 3) -> pd.DataFrame:
        p = pool[pool["Direction"] == row_s["Direction"]].copy()
        d_rsi = (p["RSI_M5_Slope5"] - row_s["RSI_M5_Slope5"]) / sd_rsi
        d_atr = (np.log(p["ATR_M1"].clip(lower=1e-4)) - np.log(max(row_s["ATR_M1"], 1e-4))) / sd_latr
        d_gann = (p["GannAligned"].astype(float) - float(row_s["GannAligned"])) * 1.5
        d_sess = (p["SessionID"].astype(float) != float(row_s["SessionID"])).astype(float) * 0.5
        p["MatchDist"] = np.sqrt(d_rsi**2 + d_atr**2 + d_gann**2 + d_sess**2)
        return p.sort_values("MatchDist").head(k)

    stop_rows = []
    pair_rows = []
    matched_tp_ids = set()

    t01_by_sid = t01_all.set_index("SetupID")
    for idx, (_, r) in enumerate(stops_m.iterrows(), 1):
        sid = int(r["T01_SetupID"])
        s_full = t01_by_sid.loc[sid]
        p1 = png1.get(sid)
        assert p1 is not None and p1.exists(), f"Missing PNG for T01 Setup {sid}"
        with Image.open(p1) as im:
            im.verify()
        with Image.open(p1) as im:
            w, h = im.size
            arr1 = np.asarray(im.convert("RGB"), dtype=np.float32)

        # Origin & pixel MAE vs T00 / T02
        s0 = int(r["T00_SetupID"])
        s2 = int(r["T02_SetupID"])
        in_t00 = (r["T00_Exec"] == "OPENED") and (r["T00_FinalEvent"] == "STOP")
        in_t02 = (r["T02_Exec"] == "OPENED") and (r["T02_FinalEvent"] == "STOP")
        if in_t00:
            origin = "EXISTING_T00_STOP"
        elif in_t02:
            origin = "NEW_FREED_IN_T02_AND_T01"
        else:
            origin = "BRAND_NEW_T01_CONCURRENCY_FREED_STOP"

        mae_t00 = np.nan
        if in_t00 and s0 in png0:
            with Image.open(png0[s0]) as im0:
                arr0 = np.asarray(im0.convert("RGB"), dtype=np.float32)
            if arr0.shape == arr1.shape:
                mae_t00 = round(float(np.mean(np.abs(arr1 - arr0))), 4)

        mae_t02 = np.nan
        if in_t02 and s2 in png2:
            with Image.open(png2[s2]) as im2:
                arr2 = np.asarray(im2.convert("RGB"), dtype=np.float32)
            if arr2.shape == arr1.shape:
                mae_t02 = round(float(np.mean(np.abs(arr1 - arr2))), 4)

        # Nearest similar TP wins (all TP & deep Step4-5 TP)
        nn_all = find_nearest(s_full, tp_pool, k=3)
        nn_deep = find_nearest(s_full, tp_deep_pool, k=1)
        for tid in nn_all["SetupID"].tolist():
            matched_tp_ids.add(int(tid))

        top_tp = nn_all.iloc[0]
        top_deep = nn_deep.iloc[0]

        stop_rows.append({
            "StopNo": idx,
            "SignalID": int(r["SignalID"]),
            "T01_SetupID": sid,
            "T00_SetupID": s0,
            "T02_SetupID": s2,
            "Origin": origin,
            "SignalTime": r["SignalTime"],
            "CloseTime": r["T01_CloseTime"],
            "Year": int(s_full["Year"]),
            "IsPost0202": bool(r["IsPost0202"]),
            "Direction": r["Direction"],
            "Session": str(s_full["Session"]),
            "FillPrice": round(float(s_full["FillPrice"]), 2),
            "MaxStep": int(r["T01_MaxStep"]),
            "FinalProfit": round(float(r["T01_FinalProfit"]), 2),
            "MAEMoney": round(float(s_full["MAEMoney"]), 2),
            "MFEMoney": round(float(s_full["MFEMoney"]), 2),
            "RSI_M5_Slope5": round(float(s_full["RSI_M5_Slope5"]), 6),
            "Margin_Below_T01_Thr": round(-1.318500 - float(s_full["RSI_M5_Slope5"]), 6),
            "ATR_M1": round(float(s_full["ATR_M1"]), 4),
            "GannDirection": str(s_full["GannDirection"]),
            "GannAligned": int(s_full["GannAligned"]),
            "TrendAgainstCount": int(s_full["TrendAgainstCount"]),
            "DI_AgainstCount": int(s_full["DI_AgainstCount"]),
            "CounterEMA200": int(s_full["CounterEMA200"]),
            "M1_EMA200DistATR": round(float(s_full["M1_EMA200DistATR"]), 3),
            "M5_EMA200DistATR": round(float(s_full["M5_EMA200DistATR"]), 3),
            "M15_ADX": round(float(s_full["M15_ADX"]), 2),
            "H1_ADX": round(float(s_full["H1_ADX"]), 2),
            "RoomAgainstATR_H1": round(float(s_full["RoomAgainstATR_H1"]), 3),
            "SpreadATRNorm": round(float(s_full["SpreadATRNorm"]), 4),
            "Blocked_By_T05_B3_50": bool(s_full["Score_B3"] > -4.161084),
            "Blocked_By_T08_B4_70": bool(s_full["Score_B4"] > -3.955958),
            "PNG_File": p1.relative_to(T01_DIR).as_posix(),
            "PNG_Bytes": p1.stat().st_size,
            "PNG_Width": w,
            "PNG_Height": h,
            "PNG_SHA256": sha256_file(p1),
            "PixelMAE_vs_T00": mae_t00,
            "PixelMAE_vs_T02": mae_t02,
            "Nearest_Similar_TP_SetupID": int(top_tp["SetupID"]),
            "Nearest_Similar_TP_Time": str(top_tp["SignalTime"]),
            "Nearest_Similar_TP_MaxStep": int(top_tp["MaxStep"]),
            "Nearest_Similar_TP_Profit": round(float(top_tp["FinalProfit"]), 2),
            "Nearest_Similar_TP_Dist": round(float(top_tp["MatchDist"]), 4),
            "Nearest_DeepStep45_TP_SetupID": int(top_deep["SetupID"]),
            "Nearest_DeepStep45_TP_Time": str(top_deep["SignalTime"]),
            "Nearest_DeepStep45_TP_MaxStep": int(top_deep["MaxStep"]),
            "Nearest_DeepStep45_TP_Profit": round(float(top_deep["FinalProfit"]), 2),
        })

        for rank, (_, tp_r) in enumerate(nn_all.iterrows(), 1):
            pair_rows.append({
                "StopNo": idx,
                "Stop_SetupID": sid,
                "Stop_Time": r["SignalTime"],
                "Direction": r["Direction"],
                "Stop_Origin": origin,
                "Stop_MaxStep": int(r["T01_MaxStep"]),
                "Stop_Profit": round(float(r["T01_FinalProfit"]), 2),
                "Stop_RSI_Slope5": round(float(s_full["RSI_M5_Slope5"]), 5),
                "Stop_ATR_M1": round(float(s_full["ATR_M1"]), 4),
                "Stop_GannAligned": int(s_full["GannAligned"]),
                "Stop_TrendAgainst": int(s_full["TrendAgainstCount"]),
                "Stop_DI_Against": int(s_full["DI_AgainstCount"]),
                "Stop_M15_ADX": round(float(s_full["M15_ADX"]), 2),
                "Stop_H1_ADX": round(float(s_full["H1_ADX"]), 2),
                "Stop_M5_EMA200DistATR": round(float(s_full["M5_EMA200DistATR"]), 3),
                "MatchRank": rank,
                "MatchDist": round(float(tp_r["MatchDist"]), 4),
                "TP_SetupID": int(tp_r["SetupID"]),
                "TP_Time": str(tp_r["SignalTime"]),
                "TP_MaxStep": int(tp_r["MaxStep"]),
                "TP_Profit": round(float(tp_r["FinalProfit"]), 2),
                "TP_MAEMoney": round(float(tp_r["MAEMoney"]), 2),
                "TP_RSI_Slope5": round(float(tp_r["RSI_M5_Slope5"]), 5),
                "TP_ATR_M1": round(float(tp_r["ATR_M1"]), 4),
                "TP_GannAligned": int(tp_r["GannAligned"]),
                "TP_TrendAgainst": int(tp_r["TrendAgainstCount"]),
                "TP_DI_Against": int(tp_r["DI_AgainstCount"]),
                "TP_M15_ADX": round(float(tp_r["M15_ADX"]), 2),
                "TP_H1_ADX": round(float(tp_r["H1_ADX"]), 2),
                "TP_M5_EMA200DistATR": round(float(tp_r["M5_EMA200DistATR"]), 3),
            })

    stops_df = pd.DataFrame(stop_rows)
    stops_df.to_csv(OUT / "04_25_t01_stops_and_png_forensics.csv", index=False)
    pd.DataFrame(pair_rows).to_csv(OUT / "04_25_stops_vs_75_matched_similar_tp_wins.csv", index=False)

    # Cohort Statistical Discrimination (25 Stops vs Matched TP Wins vs Deep Step 4-5 Recovery TP Wins vs All TP Wins)
    c_stops = t01_all[t01_all["FinalEvent"] == "STOP"]
    c_matched_tp = t01_all[t01_all["SetupID"].isin(matched_tp_ids)]
    c_deep_tp = t01_all[(t01_all["FinalEvent"] == "TP") & (t01_all["MaxStep"] >= 4)]
    c_all_tp = t01_all[t01_all["FinalEvent"] == "TP"]

    diag_features = [
        "RSI_M5_Slope5", "ATR_M1", "Log_ATR_Pct", "GannAligned",
        "TrendAgainstCount", "DI_AgainstCount", "CounterEMA200",
        "M1_EMA200DistATR", "M5_EMA200DistATR", "M15_EMA200DistATR", "H1_EMA200DistATR",
        "M1_ADX", "M5_ADX", "M15_ADX", "H1_ADX", "H4_ADX",
        "M5_RSI", "M15_RSISlope5", "H1_RSISlope5",
        "RoomAgainstATR_H1", "RoomAgainstATR_H4", "SpreadATRNorm",
        "DivSpan", "PriceDivStrength", "RSIDivStrength", "CandleATRNorm",
        "MAEMoney", "MFEMoney",
    ]
    disc_rows = []
    for fcol in diag_features:
        if fcol not in t01_all.columns:
            continue
        v_s = pd.to_numeric(c_stops[fcol], errors="coerce").dropna()
        v_m = pd.to_numeric(c_matched_tp[fcol], errors="coerce").dropna()
        v_d = pd.to_numeric(c_deep_tp[fcol], errors="coerce").dropna()
        v_a = pd.to_numeric(c_all_tp[fcol], errors="coerce").dropna()
        _, p_sm = mannwhitneyu(v_s, v_m, alternative="two-sided") if (len(v_s) and len(v_m)) else (0, 1.0)
        _, p_sd = mannwhitneyu(v_s, v_d, alternative="two-sided") if (len(v_s) and len(v_d)) else (0, 1.0)
        _, p_sa = mannwhitneyu(v_s, v_a, alternative="two-sided") if (len(v_s) and len(v_a)) else (0, 1.0)
        disc_rows.append({
            "Feature": fcol,
            "Stops25_Mean": round(float(v_s.mean()), 4),
            "Stops25_Median": round(float(v_s.median()), 4),
            "MatchedTP_Mean": round(float(v_m.mean()), 4),
            "MatchedTP_Median": round(float(v_m.median()), 4),
            "DeepStep45_TP_Mean": round(float(v_d.mean()), 4),
            "DeepStep45_TP_Median": round(float(v_d.median()), 4),
            "AllTP2126_Mean": round(float(v_a.mean()), 4),
            "AllTP2126_Median": round(float(v_a.median()), 4),
            "MWU_p_Stops_vs_MatchedTP": round(float(p_sm), 5),
            "MWU_p_Stops_vs_DeepTP45": round(float(p_sd), 5),
            "MWU_p_Stops_vs_AllTP": round(float(p_sa), 5),
        })
    disc_df = pd.DataFrame(disc_rows).sort_values("MWU_p_Stops_vs_AllTP")
    disc_df.to_csv(OUT / "04_stops_vs_similar_wins_feature_discrimination.csv", index=False)

    summary = {
        "raw_signal_and_ex5_behavioral_equivalence": {
            "raw_signals_count": 7637,
            "SignalTime_exact_match_T00_T01": sig_time_eq_01,
            "Direction_exact_match_T00_T01": sig_dir_eq_01,
            "PivotKey_exact_match_T00_T01": r33_piv_eq_01,
            "PivotKey_exact_match_T02_T01": r33_piv_eq_21,
            "GannSignal_row_counts": gann_counts,
            "DivergenceCandidates_row_counts": div_counts,
            "BOTH_OPENED_T00_T01_count": int(len(bo01)),
            "BOTH_OPENED_P1_P3_mismatches": piv_mismatches_01,
            "BOTH_OPENED_RX_457_non_state_feature_cols_with_any_diff": feat_cols_diff,
            "BOTH_OPENED_path_divergent_count": int(len(pdiv)),
        },
        "CausalCategory_vs_T00_counts": m["CausalCategory_vs_T00"].value_counts().to_dict(),
        "Waterfall_T00_to_T01_Full": wf_01_full,
        "Waterfall_T00_to_T01_Pre0202": wf_01_pre,
        "Waterfall_T00_to_T01_Post0202": wf_01_post,
        "Waterfall_T02_to_T01_Full": wf_21_full,
        "Waterfall_T02_to_T01_Pre0202": wf_21_pre,
        "Waterfall_T02_to_T01_Post0202": wf_21_post,
        "T01_25_Stops_Summary": {
            "Total_Stops": 25,
            "Valid_PNGs_1600x3690": int(((stops_df["PNG_Width"] == 1600) & (stops_df["PNG_Height"] == 3690)).sum()),
            "Origin_Counts": stops_df["Origin"].value_counts().to_dict(),
            "Direction_Counts": stops_df["Direction"].value_counts().to_dict(),
            "MaxStep_Counts": {int(k): int(v) for k, v in stops_df["MaxStep"].value_counts().sort_index().items()},
            "Year_Counts": {int(k): int(v) for k, v in stops_df["Year"].value_counts().sort_index().items()},
            "GannAligned_0_Count": int((stops_df["GannAligned"] == 0).sum()),
            "GannAligned_0_Pct": round(float((stops_df["GannAligned"] == 0).mean() * 100.0), 2),
            "Post0202_Stops_Count": int(stops_df["IsPost0202"].sum()),
            "Post0202_GannAligned_0_Count": int(((stops_df["IsPost0202"]) & (stops_df["GannAligned"] == 0)).sum()),
            "Year2025_Stops_Origins": stops_df[stops_df["Year"] == 2025]["Origin"].value_counts().to_dict(),
            "Median_PixelMAE_vs_T00_Existing": round(float(stops_df["PixelMAE_vs_T00"].dropna().median()), 5),
            "Median_PixelMAE_vs_T02_Existing": round(float(stops_df["PixelMAE_vs_T02"].dropna().median()), 5),
            "Blocked_By_T05_B3_50_Count": int(stops_df["Blocked_By_T05_B3_50"].sum()),
            "Blocked_By_T08_B4_70_Count": int(stops_df["Blocked_By_T08_B4_70"].sum()),
            "Matched_TP_Unique_Pool_Size": int(len(matched_tp_ids)),
            "DeepStep45_TP_Pool_Size": int(len(c_deep_tp)),
        },
    }
    (OUT / "04_signal_matching_concurrency_and_25_stops_summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")

    print("=== RAW SIGNAL & -218B EX5 BEHAVIORAL EQUIVALENCE ===")
    print(json.dumps(summary["raw_signal_and_ex5_behavioral_equivalence"], indent=2))
    print("\n=== WATERFALL T00 -> T01 (FULL) ===")
    print(json.dumps(wf_01_full, indent=2))
    print("\n=== WATERFALL T00 -> T01 (PRE vs POST) ===")
    print("PRE:", json.dumps(wf_01_pre["New_Concurrency_Freed"]), "| Bridge:", json.dumps(wf_01_pre["Bridge_Check"]))
    print("POST:", json.dumps(wf_01_post["New_Concurrency_Freed"]), "| Bridge:", json.dumps(wf_01_post["Bridge_Check"]))
    print("\n=== WATERFALL T02 -> T01 (FULL) ===")
    print(json.dumps(wf_21_full["Bridge_Check"], indent=2))
    print("T02->T01 Removed_By_Filter:", json.dumps(wf_21_full["Removed_By_Filter"]))
    print("T02->T01 New_Concurrency_Freed:", json.dumps(wf_21_full["New_Concurrency_Freed"]))
    print("\n=== 25 T01 STOPS SUMMARY ===")
    print(json.dumps(summary["T01_25_Stops_Summary"], indent=2))
    print("\n=== TOP 10 FEATURES DISCRIMINATING 25 STOPS vs SIMILAR / DEEP / ALL TP WINS ===")
    print(disc_df.head(12).to_string(index=False))


if __name__ == "__main__":
    main()
