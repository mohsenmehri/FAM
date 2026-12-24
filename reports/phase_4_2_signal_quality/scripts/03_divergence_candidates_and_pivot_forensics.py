#!/usr/bin/env python3
"""
FAM Phase 4.2 — Step 03: Full 1,118,248-Row DivergenceCandidates & P1/P2/P3 Pivot Forensics
  - Streams ALL 1,118,248 rows (55 columns) of DivergenceCandidates.csv
  - Produces exact universe statistics across PatternType (REGULAR vs HIDDEN), PivotScale
    (SUPER_MINOR, MINOR, MID_MAJOR, MAJOR), Side (BUY/SELL), LineClearPass, RSILag1/2/3,
    ConfirmationDelay (ConfirmationTime - P3PivotTime), Gaps, Span, Prominence, QualityScores
  - Strictly separates Tier A (Exact Full 3-Pivot Match: Side+Confirm+P1+P2+P3) from
    Tier B (Exact P3+Confirm Anchor Match where ResearchFindBest selected an alternative
    higher-QualityScore P1'/P2' ignoring LineClearPass & state.active_end)
  - Analyzes P1/P2/P3 pivot quality, gaps, angle, strength, confirmation delay, multi-scale
    concurrence, and same/opposite-side HIDDEN co-occurrence on all 6,341 executed setups (105 STOP vs 6,235 TP)
"""
from __future__ import annotations
import os
import pathlib
import numpy as np
import pandas as pd
from scipy import stats

REPO_ROOT = pathlib.Path(__file__).resolve().parents[3]
OUT_DIR = REPO_ROOT / "reports" / "phase_4_2_signal_quality" / "results"
OUT_DIR.mkdir(parents=True, exist_ok=True)
EXT_DIR = pathlib.Path(os.environ.get("FAM_P42_EXT_DIR", "/tmp/fam_p42_isolated/extracted"))
DATA = EXT_DIR / "data" / "Files"
DIV_CSV = next((EXT_DIR / "divcand").rglob("*DivergenceCandidates.csv"))

NUM_COLS = [
    "ConfirmDelaySec", "RSILag1", "RSILag2", "RSILag3", "Gap12", "Gap23", "Span",
    "PriceSpreadATR4", "PriceSpreadATR14", "RSISpread",
    "PromP1ATR14", "PromP2ATR14", "PromP3ATR14", "MinPromATR14",
    "GapSymmetry", "LineClearPass", "LegacyFiltersPass", "LegacyZonePass",
    "QualityScore", "PriceScore", "RSIScore", "ProminenceScore", "SymmetryScore", "ZoneScore",
]


def cohens_d(a: np.ndarray, b: np.ndarray) -> float:
    a = a[np.isfinite(a)]
    b = b[np.isfinite(b)]
    if len(a) < 2 or len(b) < 2:
        return np.nan
    va, vb = np.var(a, ddof=1), np.var(b, ddof=1)
    pooled = np.sqrt(((len(a) - 1) * va + (len(b) - 1) * vb) / (len(a) + len(b) - 2))
    return float((np.mean(a) - np.mean(b)) / pooled) if pooled > 0 else 0.0


def roc_auc_fast(y_bin: np.ndarray, x: np.ndarray) -> float:
    mask = np.isfinite(x) & np.isfinite(y_bin)
    y = y_bin[mask]
    xv = x[mask]
    n1 = int(y.sum())
    n0 = len(y) - n1
    if n1 == 0 or n0 == 0:
        return np.nan
    ranks = stats.rankdata(xv)
    u = ranks[y == 1].sum() - n1 * (n1 + 1) / 2.0
    return float(u / (n1 * n0))


def main() -> None:
    rx_f = pd.read_csv(DATA / "RX_XAUUSD_RX_1388707200_XAUUSD_Features.csv", low_memory=False)
    rx_l = pd.read_csv(DATA / "RX_XAUUSD_RX_1388707200_XAUUSD_Labels.csv", low_memory=False)
    r33 = pd.read_csv(DATA / "FAM_R33_XAUUSD_M0_1388707200_7854.csv", low_memory=False)
    rx = rx_f.merge(rx_l, on="SetupID", suffixes=("", "_lbl"), validate="one_to_one")

    rx_conf_times = set(rx["SignalTime"].astype(str))
    r33_sig_keys = set(zip(r33["Side"].astype(str), r33["SignalBar"].astype(str)))

    # Streaming accumulators for all 1,118,248 rows grouped by (PatternType, PivotScale, Side)
    acc = {}
    pt_acc = {}
    matched_conf_chunks = []
    r33_minor_reg_count = 0
    total_rows = 0

    for ch in pd.read_csv(DIV_CSV, sep=";", chunksize=200000, low_memory=False):
        total_rows += len(ch)
        p3_dt = pd.to_datetime(ch["P3PivotTime"], format="%Y.%m.%d %H:%M:%S", errors="coerce")
        cf_dt = pd.to_datetime(ch["ConfirmationTime"], format="%Y.%m.%d %H:%M:%S", errors="coerce")
        ch["ConfirmDelaySec"] = (cf_dt - p3_dt).dt.total_seconds()

        # Check R33 overlap for MINOR REGULAR
        sub_mr = ch[(ch["PivotScale"] == "MINOR") & (ch["PatternType"] == "REGULAR")]
        if len(sub_mr):
            k_mr = list(zip(sub_mr["Side"].astype(str), sub_mr["ConfirmationTime"].astype(str)))
            r33_minor_reg_count += sum(1 for k in k_mr if k in r33_sig_keys)

        # Groupby summary accumulation (sum, sumsq, count, min, max)
        for (pt, sc, sd), grp in ch.groupby(["PatternType", "PivotScale", "Side"]):
            key = (pt, sc, sd)
            if key not in acc:
                acc[key] = {"n": 0, "sum": {c: 0.0 for c in NUM_COLS}, "sq": {c: 0.0 for c in NUM_COLS},
                            "cnt": {c: 0 for c in NUM_COLS}}
            acc[key]["n"] += len(grp)
            for c in NUM_COLS:
                vals = pd.to_numeric(grp[c], errors="coerce").dropna().to_numpy(dtype=np.float64)
                acc[key]["cnt"][c] += len(vals)
                if len(vals):
                    acc[key]["sum"][c] += float(vals.sum())
                    acc[key]["sq"][c] += float((vals * vals).sum())

        for pt, grp in ch.groupby("PatternType"):
            if pt not in pt_acc:
                pt_acc[pt] = {"n": 0, "sum": {c: 0.0 for c in NUM_COLS}, "sq": {c: 0.0 for c in NUM_COLS},
                              "cnt": {c: 0 for c in NUM_COLS}}
            pt_acc[pt]["n"] += len(grp)
            for c in NUM_COLS:
                vals = pd.to_numeric(grp[c], errors="coerce").dropna().to_numpy(dtype=np.float64)
                pt_acc[pt]["cnt"][c] += len(vals)
                if len(vals):
                    pt_acc[pt]["sum"][c] += float(vals.sum())
                    pt_acc[pt]["sq"][c] += float((vals * vals).sum())

        # Keep ALL rows whose ConfirmationTime matches ANY executed RX setup (both same-side AND opposite-side, all scales, REGULAR & HIDDEN!)
        m_cf = ch["ConfirmationTime"].astype(str).isin(rx_conf_times)
        if m_cf.any():
            matched_conf_chunks.append(ch.loc[m_cf].copy())

    assert total_rows == 1118248, f"Expected 1,118,248 rows, got {total_rows}"

    # 1. Universe summary CSV (PatternType x PivotScale x Side)
    univ_rows = []
    for (pt, sc, sd), st in sorted(acc.items()):
        rec = {"PatternType": pt, "PivotScale": sc, "Side": sd, "Count": st["n"],
               "PctOfUniverse": round(100.0 * st["n"] / total_rows, 4)}
        for c in NUM_COLS:
            cnt = st["cnt"][c]
            mean = st["sum"][c] / cnt if cnt else np.nan
            var = max(0.0, (st["sq"][c] / cnt) - mean * mean) if cnt > 1 else np.nan
            rec[f"{c}_Mean"] = round(mean, 6) if np.isfinite(mean) else np.nan
            if c in {"QualityScore", "Span", "RSISpread", "PriceSpreadATR14", "MinPromATR14", "ConfirmDelaySec"}:
                rec[f"{c}_SD"] = round(np.sqrt(var), 6) if np.isfinite(var) else np.nan
        univ_rows.append(rec)
    univ_df = pd.DataFrame(univ_rows)
    univ_df.to_csv(OUT_DIR / "03_divcand_universe_summary.csv", index=False)

    # 2. Regular vs Hidden direct comparison across all 1,118,248 rows
    rvh_rows = []
    for c in NUM_COLS:
        rm = pt_acc["REGULAR"]["sum"][c] / max(1, pt_acc["REGULAR"]["cnt"][c])
        hm = pt_acc["HIDDEN"]["sum"][c] / max(1, pt_acc["HIDDEN"]["cnt"][c])
        rv = max(0.0, pt_acc["REGULAR"]["sq"][c] / max(1, pt_acc["REGULAR"]["cnt"][c]) - rm * rm)
        hv = max(0.0, pt_acc["HIDDEN"]["sq"][c] / max(1, pt_acc["HIDDEN"]["cnt"][c]) - hm * hm)
        rsd, hsd = np.sqrt(rv), np.sqrt(hv)
        pooled = np.sqrt((rv + hv) / 2.0)
        d_val = (rm - hm) / pooled if pooled > 0 else 0.0
        rvh_rows.append({
            "Feature": c,
            "REGULAR_N": pt_acc["REGULAR"]["cnt"][c],
            "REGULAR_Mean": round(rm, 6),
            "REGULAR_SD": round(rsd, 6),
            "HIDDEN_N": pt_acc["HIDDEN"]["cnt"][c],
            "HIDDEN_Mean": round(hm, 6),
            "HIDDEN_SD": round(hsd, 6),
            "Diff_RegMinusHid": round(rm - hm, 6),
            "Cohens_d_RegVsHid": round(d_val, 4),
        })
    pd.DataFrame(rvh_rows).to_csv(OUT_DIR / "03_regular_vs_hidden_comparison.csv", index=False)

    # 3. Exact Join of ALL 6,341 executed RX setups to DivergenceCandidates
    dc_at_rx = pd.concat(matched_conf_chunks, ignore_index=True)

    # Build lookup structures indexed by ConfirmationTime
    # For each RX SetupID, find:
    #  - Same-side REGULAR candidates at ConfirmationTime across all 4 scales
    #  - Exact Tier A full 3-pivot match (MINOR preferred, then any scale)
    #  - Tier B exact P3+Confirm MINOR REGULAR candidate (from ReferenceResearchFindBest)
    #  - Multi-scale concurrence count (how many of 4 scales fired same-side REGULAR at ConfirmationTime)
    #  - Same-side HIDDEN & Opposite-side REGULAR / HIDDEN co-occurrence at ConfirmationTime!
    dc_by_time = {t: grp for t, grp in dc_at_rx.groupby("ConfirmationTime")}
    join_records = []

    rx_sig_dt = pd.to_datetime(rx["SignalTime"], format="%Y.%m.%d %H:%M:%S")
    rx_fill_dt = pd.to_datetime(rx["Step1FillTime"], format="%Y.%m.%d %H:%M:%S")
    rx_p3_dt = pd.to_datetime(rx["P3Time"], format="%Y.%m.%d %H:%M:%S")
    rx_p2_dt = pd.to_datetime(rx["P2Time"], format="%Y.%m.%d %H:%M:%S")
    rx_p1_dt = pd.to_datetime(rx["P1Time"], format="%Y.%m.%d %H:%M:%S")

    for idx, row in rx.iterrows():
        st = str(row["SignalTime"])
        sd = str(row["Direction"])
        opp = "SELL" if sd == "BUY" else "BUY"
        sub = dc_by_time.get(st, pd.DataFrame())

        same_reg = sub[(sub["Side"] == sd) & (sub["PatternType"] == "REGULAR")] if len(sub) else pd.DataFrame()
        same_hid = sub[(sub["Side"] == sd) & (sub["PatternType"] == "HIDDEN")] if len(sub) else pd.DataFrame()
        opp_reg = sub[(sub["Side"] == opp) & (sub["PatternType"] == "REGULAR")] if len(sub) else pd.DataFrame()
        opp_hid = sub[(sub["Side"] == opp) & (sub["PatternType"] == "HIDDEN")] if len(sub) else pd.DataFrame()

        scales_same_reg = sorted(same_reg["PivotScale"].unique().tolist()) if len(same_reg) else []
        exact3_all = same_reg[
            (same_reg["P1Time"] == row["P1Time"]) &
            (same_reg["P2Time"] == row["P2Time"]) &
            (same_reg["P3Time"] == row["P3Time"])
        ] if len(same_reg) else pd.DataFrame()
        exact3_minor = exact3_all[exact3_all["PivotScale"] == "MINOR"] if len(exact3_all) else pd.DataFrame()
        minor_reg = same_reg[same_reg["PivotScale"] == "MINOR"] if len(same_reg) else pd.DataFrame()

        if len(exact3_minor):
            match_tier = "TIER_A_EXACT_3PIVOT_MINOR"
            chosen = exact3_minor.iloc[0]
        elif len(exact3_all):
            match_tier = "TIER_A_EXACT_3PIVOT_OTHER_SCALE"
            chosen = exact3_all.iloc[0]
        elif len(minor_reg):
            match_tier = "TIER_B_EXACT_P3_CONFIRM_MINOR_ALT_P1P2"
            chosen = minor_reg.iloc[0]
        elif len(same_reg):
            match_tier = "TIER_B_EXACT_P3_CONFIRM_OTHER_SCALE"
            chosen = same_reg.iloc[0]
        else:
            match_tier = "UNMATCHED"
            chosen = None

        rec = {
            "SetupID": int(row["SetupID"]),
            "SignalTime": st,
            "Direction": sd,
            "FinalEvent": row["FinalEvent"],
            "MaxStep": int(row["MaxStep"]),
            "FinalProfit": float(row["FinalProfit"]),
            "PivotJoinTier": match_tier,
            "Exact3PivotMatch": match_tier.startswith("TIER_A"),
            "Exact3PivotMatch_MINOR": match_tier == "TIER_A_EXACT_3PIVOT_MINOR",
            "RX_P3_to_Signal_Sec": float((rx_sig_dt.iloc[idx] - rx_p3_dt.iloc[idx]).total_seconds()),
            "RX_Signal_to_Fill_Sec": float((rx_fill_dt.iloc[idx] - rx_sig_dt.iloc[idx]).total_seconds()),
            "RX_P1_to_P2_Min": float((rx_p2_dt.iloc[idx] - rx_p1_dt.iloc[idx]).total_seconds() / 60.0),
            "RX_P2_to_P3_Min": float((rx_p3_dt.iloc[idx] - rx_p2_dt.iloc[idx]).total_seconds() / 60.0),
            "RX_P1_to_P3_Min": float((rx_p3_dt.iloc[idx] - rx_p1_dt.iloc[idx]).total_seconds() / 60.0),
            "MultiScaleSameRegCount": len(scales_same_reg),
            "Has_SUPER_MINOR_Reg": int("SUPER_MINOR" in scales_same_reg),
            "Has_MINOR_Reg": int("MINOR" in scales_same_reg),
            "Has_MID_MAJOR_Reg": int("MID_MAJOR" in scales_same_reg),
            "Has_MAJOR_Reg": int("MAJOR" in scales_same_reg),
            "SameSideHiddenCount": len(same_hid),
            "OppSideRegCount": len(opp_reg),
            "OppSideHiddenCount": len(opp_hid),
        }
        if chosen is not None:
            for col in [
                "PivotScale", "PatternType", "ConfirmDelaySec", "RSILag1", "RSILag2", "RSILag3",
                "Gap12", "Gap23", "Span", "PriceSpreadATR4", "PriceSpreadATR14", "RSISpread",
                "PromP1ATR14", "PromP2ATR14", "PromP3ATR14", "MinPromATR14", "GapSymmetry",
                "LineClearPass", "QualityScore", "PriceScore", "RSIScore",
                "ProminenceScore", "SymmetryScore", "ZoneScore",
            ]:
                rec[f"DC_{col}"] = chosen[col]
        join_records.append(rec)

    join_df = pd.DataFrame(join_records)
    join_df.to_csv(OUT_DIR / "03_executed_setups_pivot_join_audit.csv", index=False)

    # 4. Pivot Quality Forensics: STOP (105) vs TP (6,235) across ALL RX real executed pivot features
    #    + Tier-A-only strict subset for DivergenceCandidates-exclusive features (Prominence, QualityScore, RSILag)
    full = rx.merge(join_df.drop(columns=["SignalTime", "Direction", "FinalEvent", "MaxStep", "FinalProfit"]),
                    on="SetupID", validate="one_to_one")
    closed = full[full["FinalEvent"].isin(["STOP", "TP"])].copy()
    closed["is_stop"] = (closed["FinalEvent"] == "STOP").astype(int)
    closed["is_s4p"] = (closed["MaxStep"] >= 4).astype(int)
    # Directional RSI features (so BUY oversold and SELL overbought map to same extremeness scale!)
    is_buy = closed["Direction"] == "BUY"
    closed["P1RSI_Extremeness"] = np.where(is_buy, 50.0 - closed["P1RSI"], closed["P1RSI"] - 50.0)
    closed["P2RSI_Extremeness"] = np.where(is_buy, 50.0 - closed["P2RSI"], closed["P2RSI"] - 50.0)
    closed["P3RSI_Extremeness"] = np.where(is_buy, 50.0 - closed["P3RSI"], closed["P3RSI"] - 50.0)
    closed["P1P3_RSI_Delta_Dir"] = np.where(is_buy, closed["P3RSI"] - closed["P1RSI"], closed["P1RSI"] - closed["P3RSI"])
    closed["P1P3_Price_Delta_ATR"] = np.abs(closed["P3Price"] - closed["P1Price"]) / closed["M1_ATR"].replace(0, np.nan)
    closed["P2P3_Price_Delta_ATR"] = np.abs(closed["P3Price"] - closed["P2Price"]) / closed["M1_ATR"].replace(0, np.nan)
    closed["P1P2_Price_Delta_ATR"] = np.abs(closed["P2Price"] - closed["P1Price"]) / closed["M1_ATR"].replace(0, np.nan)
    closed["GapAsymmetry"] = np.abs(closed["DivGap12"] - closed["DivGap23"]) / closed["DivSpan"].replace(0, np.nan)
    closed["Log_Signal_to_Fill_Sec"] = np.log1p(np.maximum(0.0, closed["RX_Signal_to_Fill_Sec"]))

    pivot_specs = [
        # (col, scope, label)
        ("P1RSI_Extremeness", "ALL_EXECUTED_RX", "P1 RSI Extremeness from 50 (dir-aligned)"),
        ("P2RSI_Extremeness", "ALL_EXECUTED_RX", "P2 RSI Extremeness from 50 (dir-aligned)"),
        ("P3RSI_Extremeness", "ALL_EXECUTED_RX", "P3 RSI Extremeness from 50 (dir-aligned)"),
        ("P1P3_RSI_Delta_Dir", "ALL_EXECUTED_RX", "RSI Divergence Amplitude |P3-P1| (dir)"),
        ("P1P3_Price_Delta_ATR", "ALL_EXECUTED_RX", "Price Divergence Amplitude |P3-P1| / M1_ATR"),
        ("P1P2_Price_Delta_ATR", "ALL_EXECUTED_RX", "Leg 1->2 Price Move / M1_ATR"),
        ("P2P3_Price_Delta_ATR", "ALL_EXECUTED_RX", "Leg 2->3 Price Move / M1_ATR"),
        ("DivGap12", "ALL_EXECUTED_RX", "Gap P1->P2 (bars)"),
        ("DivGap23", "ALL_EXECUTED_RX", "Gap P2->P3 (bars)"),
        ("DivSpan", "ALL_EXECUTED_RX", "Total Span P1->P3 (bars)"),
        ("DivGapRatio", "ALL_EXECUTED_RX", "Gap Ratio Gap23/Gap12"),
        ("GapAsymmetry", "ALL_EXECUTED_RX", "Gap Asymmetry |G12-G23|/Span"),
        ("PriceDivStrength", "ALL_EXECUTED_RX", "Price Divergence Strength (RX)"),
        ("RSIDivStrength", "ALL_EXECUTED_RX", "RSI Divergence Strength (RX)"),
        ("DivPriceSlope", "ALL_EXECUTED_RX", "Price Slope (RX)"),
        ("DivRSISlope", "ALL_EXECUTED_RX", "RSI Slope (RX)"),
        ("DivergenceAngle", "ALL_EXECUTED_RX", "Divergence Angle (RX)"),
        ("ConfirmationAfterP3", "ALL_EXECUTED_RX", "Confirmation After P3 flag"),
        ("RSIReclaimAfterP3", "ALL_EXECUTED_RX", "RSI Reclaim After P3 flag"),
        ("RX_P3_to_Signal_Sec", "ALL_EXECUTED_RX", "Confirm Delay: SignalTime - P3Time (sec)"),
        ("RX_Signal_to_Fill_Sec", "ALL_EXECUTED_RX", "Execution Delay: Step1FillTime - SignalTime (sec)"),
        ("MultiScaleSameRegCount", "ALL_EXECUTED_DIVCAND", "Multi-Scale Same-Side REGULAR Count (1..4)"),
        ("Has_SUPER_MINOR_Reg", "ALL_EXECUTED_DIVCAND", "SUPER_MINOR Co-Confirmation (0/1)"),
        ("Has_MID_MAJOR_Reg", "ALL_EXECUTED_DIVCAND", "MID_MAJOR Co-Confirmation (0/1)"),
        ("Has_MAJOR_Reg", "ALL_EXECUTED_DIVCAND", "MAJOR Co-Confirmation (0/1)"),
        ("SameSideHiddenCount", "ALL_EXECUTED_DIVCAND", "Same-Side HIDDEN Co-Occurrence at Confirm"),
        ("OppSideRegCount", "ALL_EXECUTED_DIVCAND", "Opposite-Side REGULAR Co-Occurrence"),
        ("OppSideHiddenCount", "ALL_EXECUTED_DIVCAND", "Opposite-Side HIDDEN Co-Occurrence"),
        ("Exact3PivotMatch", "ALL_EXECUTED_DIVCAND", "Tier A Exact 3-Pivot Match with ResearchBest (0/1)"),
        # Strict Tier A exact 3-pivot subset ONLY (never mixing alternative P1'/P2' into exact pivot stats!)
        ("DC_QualityScore", "TIER_A_EXACT_3PIVOT_ONLY", "DivCand QualityScore (Tier A Exact 3-Pivot ONLY)"),
        ("DC_PriceScore", "TIER_A_EXACT_3PIVOT_ONLY", "DivCand PriceScore (Tier A Exact 3-Pivot ONLY)"),
        ("DC_RSIScore", "TIER_A_EXACT_3PIVOT_ONLY", "DivCand RSIScore (Tier A Exact 3-Pivot ONLY)"),
        ("DC_ProminenceScore", "TIER_A_EXACT_3PIVOT_ONLY", "DivCand ProminenceScore (Tier A Exact 3-Pivot ONLY)"),
        ("DC_SymmetryScore", "TIER_A_EXACT_3PIVOT_ONLY", "DivCand SymmetryScore (Tier A Exact 3-Pivot ONLY)"),
        ("DC_ZoneScore", "TIER_A_EXACT_3PIVOT_ONLY", "DivCand ZoneScore (Tier A Exact 3-Pivot ONLY)"),
        ("DC_PriceSpreadATR4", "TIER_A_EXACT_3PIVOT_ONLY", "PriceSpread / ATR4 (Tier A Exact 3-Pivot ONLY)"),
        ("DC_PriceSpreadATR14", "TIER_A_EXACT_3PIVOT_ONLY", "PriceSpread / ATR14 (Tier A Exact 3-Pivot ONLY)"),
        ("DC_RSISpread", "TIER_A_EXACT_3PIVOT_ONLY", "RSISpread (Tier A Exact 3-Pivot ONLY)"),
        ("DC_PromP1ATR14", "TIER_A_EXACT_3PIVOT_ONLY", "P1 Prominence / ATR14 (Tier A Exact 3-Pivot ONLY)"),
        ("DC_PromP2ATR14", "TIER_A_EXACT_3PIVOT_ONLY", "P2 Prominence / ATR14 (Tier A Exact 3-Pivot ONLY)"),
        ("DC_PromP3ATR14", "TIER_A_EXACT_3PIVOT_ONLY", "P3 Prominence / ATR14 (Tier A Exact 3-Pivot ONLY)"),
        ("DC_MinPromATR14", "TIER_A_EXACT_3PIVOT_ONLY", "Min(P1,P2,P3) Prominence / ATR14 (Tier A ONLY)"),
        ("DC_GapSymmetry", "TIER_A_EXACT_3PIVOT_ONLY", "GapSymmetry (Tier A Exact 3-Pivot ONLY)"),
        ("DC_RSILag1", "TIER_A_EXACT_3PIVOT_ONLY", "P1 Price-vs-RSI Bar Lag (Tier A ONLY)"),
        ("DC_RSILag2", "TIER_A_EXACT_3PIVOT_ONLY", "P2 Price-vs-RSI Bar Lag (Tier A ONLY)"),
        ("DC_RSILag3", "TIER_A_EXACT_3PIVOT_ONLY", "P3 Price-vs-RSI Bar Lag (Tier A ONLY)"),
    ]

    pq_rows = []
    for col, scope, label in pivot_specs:
        sub = closed[closed["Exact3PivotMatch"]] if scope == "TIER_A_EXACT_3PIVOT_ONLY" else closed
        s_vals = pd.to_numeric(sub.loc[sub["is_stop"] == 1, col], errors="coerce").dropna().to_numpy(dtype=float)
        t_vals = pd.to_numeric(sub.loc[sub["is_stop"] == 0, col], errors="coerce").dropna().to_numpy(dtype=float)
        if len(s_vals) < 3 or len(t_vals) < 3:
            continue
        mw_u, mw_p = stats.mannwhitneyu(s_vals, t_vals, alternative="two-sided") if (np.std(s_vals) > 0 or np.std(t_vals) > 0) else (np.nan, 1.0)
        d = cohens_d(s_vals, t_vals)
        auc = roc_auc_fast(sub["is_stop"].to_numpy(dtype=float), pd.to_numeric(sub[col], errors="coerce").to_numpy(dtype=float))
        auc_dir = max(auc, 1.0 - auc) if np.isfinite(auc) else np.nan
        pq_rows.append({
            "Feature": col,
            "Label": label,
            "Scope": scope,
            "N_Stop": len(s_vals),
            "N_TP": len(t_vals),
            "Stop_Mean": round(float(np.mean(s_vals)), 6),
            "Stop_Median": round(float(np.median(s_vals)), 6),
            "TP_Mean": round(float(np.mean(t_vals)), 6),
            "TP_Median": round(float(np.median(t_vals)), 6),
            "Cohens_d": round(d, 4),
            "ROC_AUC_Stop": round(auc, 4) if np.isfinite(auc) else np.nan,
            "ROC_AUC_Abs": round(auc_dir, 4) if np.isfinite(auc_dir) else np.nan,
            "MW_p_value": float(mw_p),
        })
    pq_df = pd.DataFrame(pq_rows)
    # Benjamini-Hochberg FDR
    pvals = pq_df["MW_p_value"].fillna(1.0).to_numpy()
    order = np.argsort(pvals)
    m = len(pvals)
    q = np.empty(m)
    prev = 1.0
    for rank_rev, idx in enumerate(order[::-1]):
        rank = m - rank_rev
        val = min(prev, pvals[idx] * m / rank)
        q[idx] = val
        prev = val
    pq_df["FDR_q_value"] = np.round(q, 6)
    pq_df = pq_df.sort_values("ROC_AUC_Abs", ascending=False).reset_index(drop=True)
    pq_df.to_csv(OUT_DIR / "03_pivot_quality_stop_vs_tp.csv", index=False)

    # 5. Multi-Scale & Co-Occurrence Contingency Table
    ms_rows = []
    for name, grp_col in [
        ("MultiScaleSameRegCount", "MultiScaleSameRegCount"),
        ("PivotJoinTier", "PivotJoinTier"),
        ("Has_MAJOR_Reg", "Has_MAJOR_Reg"),
        ("Has_MID_MAJOR_Reg", "Has_MID_MAJOR_Reg"),
        ("SameSideHiddenCount", "SameSideHiddenCount"),
        ("OppSideHiddenCount", "OppSideHiddenCount"),
    ]:
        for val, g in closed.groupby(grp_col):
            n = len(g)
            ns = int(g["is_stop"].sum())
            ns4 = int(g["is_s4p"].sum())
            ms_rows.append({
                "Dimension": name,
                "Bucket": str(val),
                "N_Setups": n,
                "N_Stops": ns,
                "StopRate_Pct": round(100.0 * ns / n, 3),
                "N_Step4Plus": ns4,
                "Step4PlusRate_Pct": round(100.0 * ns4 / n, 3),
                "NetProfit_USD": round(float(g["FinalProfit"].sum()), 2),
                "Expectancy_USD": round(float(g["FinalProfit"].mean()), 3),
            })
    pd.DataFrame(ms_rows).to_csv(OUT_DIR / "03_multiscale_and_hidden_cooccurrence.csv", index=False)

    print(f"[03] Streamed {total_rows:,} DivergenceCandidates rows | R33 MINOR REGULAR match = {r33_minor_reg_count}/{len(r33)}")
    print(f"[03] Join Tiers across 6,341 RX setups: {join_df['PivotJoinTier'].value_counts().to_dict()}")
    print(f"[03] Top 8 Pivot Quality predictors (STOP vs TP):")
    print(pq_df[["Feature", "Scope", "Stop_Mean", "TP_Mean", "Cohens_d", "ROC_AUC_Stop", "FDR_q_value"]].head(8).to_string(index=False))


if __name__ == "__main__":
    main()
