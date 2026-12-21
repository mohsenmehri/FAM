#!/usr/bin/env python3
"""
Phase 3 — Part 1: Stop Forensics (All 95 ACCOUNT_STOP + Broker Stop-Out #5742 + All 178 Screenshots)

Independently analyzes all 96 stop/stop-out setups SetupID-by-SetupID directly from:
  - 20261221.log (3-decimal MT5 entry/exit deals, margin rejections, Stop-Out #5742)
  - Labels.csv, Features.csv, PositionOpenDataset_XAUUSD.csv
  - TradingDivergenceSignals.csv (DS-10), GannSignal.csv (DS-03), DivergenceCandidates.csv (QualityScore)
  - All 178 PNG screenshots (95 StopScreenshots + 83 WinScreenshots)

Strictly separates PRE_ENTRY features from POST_ENTRY_FORENSIC_ONLY regime-change fields.
Performs 1-to-5 matched-control comparison against >=5 similar successful trades per stop
matched strictly on pre-entry covariates, with paired Wilcoxon signed-rank tests.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import re
import sys
from collections import Counter, defaultdict
from decimal import Decimal
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import duckdb
import numpy as np
from PIL import Image
from scipy.stats import wilcoxon

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts.phase3_quant_research.common import (
    CONTRACT_SIZE,
    FILE2_ROOT_DEFAULT,
    OUT_DIR_DEFAULT,
    TFS_6,
    compute_emas_against_24,
    get_run_dir,
    minutes_between,
    read_csv_skip_sep,
    round_half_up_2,
    to_float,
    verify_mq5_untouched,
    write_csv,
)

RE_TS = re.compile(r"\t(\d{4}\.\d{2}\.\d{2} \d{2}:\d{2}:\d{2})\s+(.*)$")
RE_DEAL = re.compile(r"deal #(\d+) (buy|sell) ([\d.]+) XAUUSD at ([\d.]+) done \(based on order #(\d+)\)")
RE_CLOSE_POS = re.compile(r"(?:market|instant) (buy|sell) ([\d.]+) XAUUSD, close #(\d+)")
RE_SO_TRIG = re.compile(r"position stop out triggered at ([\d.]+)% \[#(\d+) (buy|sell) ([\d.]+) XAUUSD ([\d.]+)")
RE_NOT_ENOUGH = re.compile(r"not enough money for order \[#(\d+) (buy|sell) limit ([\d.]+) XAUUSD at ([\d.]+)\]")
RE_ACCT_STOP = re.compile(r"ACCOUNT_STOP\|AccountFloating=([\d.-]+)\|Limit=([\d.-]+)\|Action=([A-Z0-9_]+)")
RE_SS_NAME = re.compile(r"_S(\d+)_(BUY|SELL)_([A-Z_]+)_(ACCOUNT_STOP|TAKE_PROFIT)_(\d+)\.png$")


def parse_journal_for_96_stops(
    log_path: Path, target_sids: set, pos_by_ticket: Dict[int, Dict[str, str]]
) -> Tuple[Dict[int, Dict], Dict[int, Dict], List[Dict], List[Dict]]:
    entry_deals: Dict[int, Dict] = {}
    exit_deals: Dict[int, Dict] = {}
    pending_close: List[Tuple[int, str, Decimal]] = []
    acct_stops: List[Dict] = []
    margin_rejects: List[Dict] = []

    with open(log_path, "r", encoding="utf-16", errors="replace") as fh:
        for line_no, raw in enumerate(fh, 1):
            m_ts = RE_TS.search(raw)
            if not m_ts:
                continue
            ts, msg = m_ts.group(1), m_ts.group(2)

            if "ACCOUNT_STOP|AccountFloating=" in msg:
                m_as = RE_ACCT_STOP.search(msg)
                if m_as:
                    acct_stops.append({"line_no": line_no, "ts": ts, "floating": Decimal(m_as.group(1))})
                continue
            if "not enough money for order" in msg:
                m_nm = RE_NOT_ENOUGH.search(msg)
                if m_nm:
                    margin_rejects.append({"line_no": line_no, "ts": ts, "order": int(m_nm.group(1))})
                continue
            if "position stop out triggered at " in msg:
                m_so = RE_SO_TRIG.search(msg)
                if m_so:
                    pt = int(m_so.group(2))
                    if pt in pos_by_ticket:
                        c_side = "SELL" if m_so.group(3) == "buy" else "BUY"
                        pending_close.append((pt, c_side, Decimal(m_so.group(4))))
                continue
            if "close #" in msg:
                m_cp = RE_CLOSE_POS.search(msg)
                if m_cp:
                    pt = int(m_cp.group(3))
                    if pt in pos_by_ticket:
                        pending_close.append((pt, m_cp.group(1).upper(), Decimal(m_cp.group(2))))
                continue
            if "deal #" in msg and " done (based on order #" in msg:
                m_d = RE_DEAL.search(msg)
                if m_d:
                    ord_tkt = int(m_d.group(5))
                    side = m_d.group(2).upper()
                    vol = Decimal(m_d.group(3))
                    px = Decimal(m_d.group(4))
                    if ord_tkt in pos_by_ticket:
                        entry_deals[ord_tkt] = {"line_no": line_no, "ts": ts, "vol": vol, "px": px, "deal": int(m_d.group(1))}
                    elif pending_close:
                        for idx, (pc_pt, pc_side, pc_vol) in enumerate(pending_close):
                            if pc_side == side and pc_vol == vol and pc_pt not in exit_deals:
                                exit_deals[pc_pt] = {"line_no": line_no, "ts": ts, "vol": vol, "px": px, "deal": int(m_d.group(1))}
                                pending_close.pop(idx)
                                break
    return entry_deals, exit_deals, acct_stops, margin_rejects


def load_candidate_quality_scores(dc_path: Path, cand_ids: set) -> Dict[str, Dict[str, float]]:
    """Use DuckDB to pull QualityScore & sub-scores for only the needed CandidateIDs in ~2s."""
    con = duckdb.connect()
    ids_list = [c for c in cand_ids if c]
    if not ids_list:
        return {}
    con.execute("CREATE TEMP TABLE wanted (cid VARCHAR)")
    con.executemany("INSERT INTO wanted VALUES (?)", [(c,) for c in ids_list])
    rows = con.execute(
        f"""
        SELECT d.CandidateID, d.QualityScore, d.PriceScore, d.RSIScore,
               d.ProminenceScore, d.SymmetryScore, d.ZoneScore,
               d.ValidComboCountOnPivot, d.CandidateRankOnPivot
        FROM read_csv('{dc_path}', delim=';', header=true) d
        INNER JOIN wanted w ON d.CandidateID = w.cid
        """
    ).fetchall()
    out = {}
    for r in rows:
        out[r[0]] = {
            "QualityScore": to_float(r[1]),
            "PriceScore": to_float(r[2]),
            "RSIScore": to_float(r[3]),
            "ProminenceScore": to_float(r[4]),
            "SymmetryScore": to_float(r[5]),
            "ZoneScore": to_float(r[6]),
            "ValidComboCountOnPivot": to_float(r[7]),
            "CandidateRankOnPivot": to_float(r[8]),
        }
    return out


def audit_178_screenshots(
    run_dir: Path,
    labels_by_sid: Dict[int, Dict[str, str]],
    feats_by_sid: Dict[int, Dict[str, str]],
    tds_by_sid: Dict[int, Dict[str, str]],
    gann_by_sid: Dict[int, Dict[str, Dict[str, str]]],
) -> Tuple[List[Dict], Dict[int, str], Dict]:
    rows: List[Dict] = []
    ss_path_by_sid: Dict[int, str] = {}
    for folder in ("StopScreenshots", "WinScreenshots"):
        for png in sorted((run_dir / folder).rglob("*.png")):
            rel = str(png.relative_to(run_dir))
            m = RE_SS_NAME.search(png.name)
            sid = int(m.group(1)) if m else -1
            side = m.group(2) if m else ""
            scale = m.group(3) if m else ""
            kind = m.group(4) if m else ""
            seq_no = int(m.group(5)) if m else -1
            raw_bytes = png.read_bytes()
            sha = hashlib.sha256(raw_bytes).hexdigest()[:16]
            with Image.open(png) as im:
                w, h = im.size
                mode = im.mode
            f = feats_by_sid.get(sid, {})
            t = tds_by_sid.get(sid, {})
            lb = labels_by_sid.get(sid, {})
            g = gann_by_sid.get(sid, {})
            is_buy = (side == "BUY")
            sgn = 1.0 if is_buy else -1.0
            sig_close = to_float(t.get("SignalBarClose"))
            emas_ag, emas_val = compute_emas_against_24(f, sig_close, is_buy)
            gann_ag = sum(
                1 for tf in TFS_6 if g.get(tf) and g[tf].get("Valid") == "1" and ((g[tf]["PrimaryFanBullish"] == "1") != is_buy)
            )
            gann_val = sum(1 for tf in TFS_6 if g.get(tf) and g[tf].get("Valid") == "1")
            atr_d = to_float(f.get("ATRDistance"))
            atr_pct = (atr_d / sig_close * 100.0) if (sig_close and sig_close > 0 and not np.isnan(atr_d)) else np.nan
            ss_path_by_sid[sid] = rel
            rows.append(
                {
                    "Category": "STOP_SCREENSHOT" if folder == "StopScreenshots" else "WIN_SCREENSHOT",
                    "SetupID": sid,
                    "SeqNo": seq_no,
                    "RelativePath": rel,
                    "Width": w,
                    "Height": h,
                    "ColorMode": mode,
                    "SizeBytes": len(raw_bytes),
                    "SHA256_16": sha,
                    "Side": side,
                    "PivotScale": scale,
                    "MaxStep": int(lb.get("MaxStep", 0)),
                    "FinalEvent": lb.get("FinalEvent", ""),
                    "FinalProfit_USD": f"{Decimal(lb.get('FinalProfit', '0')):.2f}",
                    "EntryTime": lb.get("Step1FillTime", ""),
                    "EMAsAgainst_Count": emas_ag,
                    "EMAsValid_Count": emas_val,
                    "EMAsAgainst_Pct": f"{100.0 * emas_ag / emas_val:.1f}" if emas_val > 0 else "",
                    "GannAgainst_Count": gann_ag,
                    "GannValid_Count": gann_val,
                    "ATRDistance_USD": f"{atr_d:.3f}" if not np.isnan(atr_d) else "",
                    "ATRDistance_Pct": f"{atr_pct:.4f}" if not np.isnan(atr_pct) else "",
                    "M1_ATRRegime": f"{to_float(f.get('M1_ATRRegime')):.3f}" if not np.isnan(to_float(f.get("M1_ATRRegime"))) else "",
                    "M15_ADX": f"{to_float(f.get('M15_ADX')):.2f}" if not np.isnan(to_float(f.get("M15_ADX"))) else "",
                    "H1_DI_Aligned": f"{to_float(f.get('H1_DI_Aligned')):.2f}" if not np.isnan(to_float(f.get("H1_DI_Aligned"))) else "",
                    "H4_RSI": f"{to_float(f.get('H4_RSI')):.2f}" if not np.isnan(to_float(f.get("H4_RSI"))) else "",
                    "H4_ROC10_Aligned": f"{to_float(f.get('H4_ROC10_ATR')) * sgn:.3f}" if not np.isnan(to_float(f.get("H4_ROC10_ATR"))) else "",
                }
            )

    stop_ss = [r for r in rows if r["Category"] == "STOP_SCREENSHOT"]
    win_ss = [r for r in rows if r["Category"] == "WIN_SCREENSHOT"]

    def _med(lst, col):
        vals = [float(x[col]) for x in lst if x[col] != ""]
        return float(np.median(vals)) if vals else float("nan")

    def _mean(lst, col):
        vals = [float(x[col]) for x in lst if x[col] != ""]
        return float(np.mean(vals)) if vals else float("nan")

    ss_summary = {
        "total_screenshots_verified": len(rows),
        "stop_screenshots_count": len(stop_ss),
        "win_screenshots_count": len(win_ss),
        "stop_out_5742_has_screenshot": 5742 in ss_path_by_sid,
        "all_dimensions_1600x3690": all(r["Width"] == 1600 and r["Height"] == 3690 for r in rows),
        "stop95_vs_win83_panel_comparison": {
            "EMAsAgainst_Pct_Mean": {"Stop95": round(_mean(stop_ss, "EMAsAgainst_Pct"), 2), "Win83": round(_mean(win_ss, "EMAsAgainst_Pct"), 2)},
            "GannAgainst_Count_Mean": {"Stop95": round(_mean(stop_ss, "GannAgainst_Count"), 2), "Win83": round(_mean(win_ss, "GannAgainst_Count"), 2)},
            "ATRDistance_Pct_Median": {"Stop95": round(_med(stop_ss, "ATRDistance_Pct"), 4), "Win83": round(_med(win_ss, "ATRDistance_Pct"), 4)},
            "M1_ATRRegime_Median": {"Stop95": round(_med(stop_ss, "M1_ATRRegime"), 3), "Win83": round(_med(win_ss, "M1_ATRRegime"), 3)},
            "M15_ADX_Median": {"Stop95": round(_med(stop_ss, "M15_ADX"), 2), "Win83": round(_med(win_ss, "M15_ADX"), 2)},
            "H1_DI_Aligned_Median": {"Stop95": round(_med(stop_ss, "H1_DI_Aligned"), 2), "Win83": round(_med(win_ss, "H1_DI_Aligned"), 2)},
            "H4_ROC10_Aligned_Median": {"Stop95": round(_med(stop_ss, "H4_ROC10_Aligned"), 3), "Win83": round(_med(win_ss, "H4_ROC10_Aligned"), 3)},
            "HighEMAsAgainst_GE18of24_RatePct": {
                "Stop95": round(100.0 * sum(1 for x in stop_ss if x["EMAsAgainst_Count"] >= 18) / len(stop_ss), 1),
                "Win83": round(100.0 * sum(1 for x in win_ss if x["EMAsAgainst_Count"] >= 18) / len(win_ss), 1),
            },
        },
    }
    return rows, ss_path_by_sid, ss_summary


def classify_stop_archetype(rec: Dict) -> str:
    """Transparent deterministic structural failure archetype from pre-entry + execution mechanics."""
    d_usd = float(rec["ATRDistance_USD"])
    emas_pct = float(rec["EMAsAgainst_Pct"]) if rec["EMAsAgainst_Pct"] else 0.0
    m1_reg = float(rec["M1_ATRRegime"]) if rec["M1_ATRRegime"] else 1.0
    m15_adx = float(rec["M15_ADX"]) if rec["M15_ADX"] else 0.0
    h1_di = float(rec["H1_DI_Aligned"]) if rec["H1_DI_Aligned"] else 0.0
    h4_roc = float(rec["H4_ROC10_Aligned"]) if rec["H4_ROC10_Aligned"] else 0.0
    ov_legs = int(rec["OvernightLegCount"])
    swap_res = float(rec["NonPriceResidual_SwapUSD"])

    if rec["SetupID"] == 5742:
        return "BROKER_STOP_OUT_MARGIN_DEPLETION"
    if int(rec["MarginRejectionsDuringSetup"]) > 0:
        return "MARGIN_REJECTED_LADDER_FAILURE"
    if d_usd >= 4.0:
        return "HIGH_ATR_USD_FIXED_STOP_KNOCKOUT"  # -75*D <= -$300 before Step 5!
    if m1_reg >= 2.0:
        return "VOL_SPIKE_NEWS_CHASE_ENTRY"       # e.g. #264 NFP spike
    if emas_pct >= 65.0 and (h1_di < -5.0 or h4_roc < -0.5):
        return "FULL_STACK_COUNTERTREND_FADE"     # e.g. #86 24/24 EMAs against
    if ov_legs >= 3 and swap_res <= -15.0:
        return "MULTI_DAY_BUY_SWAP_DRAG_DRIFT"
    if m15_adx < 22.0 and float(rec["ATRDistance_Pct"]) < 0.08:
        return "LOW_VOL_SQUEEZE_BREAKOUT_CASCADE"
    return "ADVERSE_IMPULSE_REVERSAL"


def run_part1(file2_root: Path = FILE2_ROOT_DEFAULT, out_dir: Path = OUT_DIR_DEFAULT) -> Dict:
    out_dir.mkdir(parents=True, exist_ok=True)
    run_dir = get_run_dir(file2_root)
    log_path = file2_root / "Files" / "20261221.log"

    labels = read_csv_skip_sep(
        run_dir / "RX_XAUUSD_RX_20140103_000000_T421755000_U889_A42298BB9_XAUUSD_PERIOD_M1_Labels.csv"
    )
    feats = read_csv_skip_sep(
        run_dir / "RX_XAUUSD_RX_20140103_000000_T421755000_U889_A42298BB9_XAUUSD_PERIOD_M1_Features.csv"
    )
    tds_all = read_csv_skip_sep(
        run_dir / "FAM_MT5Research_TESTER_123456_XAUUSD_20140103_000000_T421755000_U889_A42298BB9_XAUUSD_PERIOD_M1_TradingDivergenceSignals.csv",
        delimiter=";",
    )
    gann_all = read_csv_skip_sep(
        run_dir / "FAM_MT5Research_TESTER_123456_XAUUSD_20140103_000000_T421755000_U889_A42298BB9_XAUUSD_PERIOD_M1_GannSignal.csv",
        delimiter=";",
    )
    pos_rows = read_csv_skip_sep(run_dir / "PositionOpenDataset_XAUUSD.csv", delimiter=",")

    labels_by_sid = {int(r["SetupID"]): r for r in labels}
    feats_by_sid = {int(r["SetupID"]): r for r in feats}
    tds_by_sid = {int(r["SetupID"]): r for r in tds_all if r["WasExecuted"] == "1"}
    gann_by_sid: Dict[int, Dict[str, Dict[str, str]]] = defaultdict(dict)
    for r in gann_all:
        if r["SetupID"]:
            gann_by_sid[int(r["SetupID"])][r["Timeframe"]] = r

    # Pull QualityScore for all 5,742 executed setups' CandidateID / NearestCandidateID
    cand_ids = set()
    for r in tds_by_sid.values():
        if r.get("CandidateID"):
            cand_ids.add(r["CandidateID"])
        if r.get("NearestCandidateID"):
            cand_ids.add(r["NearestCandidateID"])
    dc_path = (
        run_dir
        / "FAM_MT5Research_TESTER_123456_XAUUSD_20140103_000000_T421755000_U889_A42298BB9_XAUUSD_PERIOD_M1_DivergenceCandidates.csv"
    )
    qual_by_cid = load_candidate_quality_scores(dc_path, cand_ids)

    # Audit all 178 screenshots
    ss_rows, ss_path_by_sid, ss_summary = audit_178_screenshots(
        run_dir, labels_by_sid, feats_by_sid, tds_by_sid, gann_by_sid
    )
    write_csv(out_dir / "screenshots_178_inventory.csv", ss_rows)

    # Group PositionOpenDataset legs by SetupID
    legs_by_sid: Dict[int, List[Dict[str, str]]] = defaultdict(list)
    pos_by_ticket: Dict[int, Dict[str, str]] = {}
    target_sids = {int(r["SetupID"]) for r in labels if r["FinalEvent"] == "STOP" or int(r["SetupID"]) == 5742}
    assert len(target_sids) == 96
    for pr in pos_rows:
        sid = int(pr["SetupID"])
        legs_by_sid[sid].append(pr)
        if sid in target_sids:
            pos_by_ticket[int(pr["PositionID"])] = pr
    for sid in legs_by_sid:
        legs_by_sid[sid].sort(key=lambda x: int(x["StepNo"]))

    entry_deals, exit_deals, acct_stops, margin_rejects = parse_journal_for_96_stops(
        log_path, target_sids, pos_by_ticket
    )
    assert len(entry_deals) == 466 and len(exit_deals) == 466 and len(acct_stops) == 95

    # Match ACCOUNT_STOP lines chronologically to the 95 STOP setups
    stop_labels_sorted = sorted(
        [labels_by_sid[s] for s in target_sids if s != 5742],
        key=lambda r: (r["CloseTime"], int(r["SetupID"])),
    )
    acct_stops_sorted = sorted(acct_stops, key=lambda x: (x["ts"], x["line_no"]))
    acct_stop_by_sid = {int(r["SetupID"]): a for r, a in zip(stop_labels_sorted, acct_stops_sorted)}

    # Pre-compute strictly pre-entry covariate table for all 5,742 setups (for 1-to-5 matched controls!)
    pre_profile: Dict[int, Dict[str, float]] = {}
    for sid in range(1, 5743):
        f = feats_by_sid[sid]
        t = tds_by_sid[sid]
        g = gann_by_sid[sid]
        is_buy = (t["Side"] == "BUY")
        sgn = 1.0 if is_buy else -1.0
        sig_close = to_float(t["SignalBarClose"])
        atr_d = to_float(f["ATRDistance"])
        atr_pct = (atr_d / sig_close * 100.0) if (sig_close and sig_close > 0 and not np.isnan(atr_d)) else np.nan
        emas_ag, emas_val = compute_emas_against_24(f, sig_close, is_buy)
        cid = t.get("CandidateID") or t.get("NearestCandidateID") or ""
        qinfo = qual_by_cid.get(cid, {})
        pre_profile[sid] = {
            "year": float(labels_by_sid[sid]["Step1FillTime"][:4]),
            "is_buy": 1.0 if is_buy else 0.0,
            "scale": t["PivotScale"],
            "session": f["Session"],
            "atr_pct": atr_pct,
            "atr_usd": atr_d,
            "spread_to_d": to_float(f["SpreadToLadderD"]),
            "emas_ag_pct": (100.0 * emas_ag / emas_val) if emas_val > 0 else np.nan,
            "emas_ag_cnt": float(emas_ag),
            "emas_val_cnt": float(emas_val),
            "m1_atr_regime": to_float(f["M1_ATRRegime"]),
            "m15_adx": to_float(f["M15_ADX"]),
            "h1_adx": to_float(f["H1_ADX"]),
            "h1_di_aligned": to_float(f["H1_DI_Aligned"]),
            "h4_di_aligned": to_float(f["H4_DI_Aligned"]),
            "h4_roc10_aligned": to_float(f["H4_ROC10_ATR"]) * sgn,
            "h4_rsi_aligned": (to_float(f["H4_RSI"]) - 50.0) * sgn,
            "gann_aligned_6": float(sum(1 for tf in TFS_6 if g.get(tf) and g[tf].get("Valid") == "1" and ((g[tf]["PrimaryFanBullish"] == "1") == is_buy))),
            "gann_abv1x1_aligned_6": float(sum(1 for tf in TFS_6 if g.get(tf) and g[tf].get("Valid") == "1" and ((g[tf]["Above1x1"] == "1") == is_buy))),
            "quality_score": qinfo.get("QualityScore", np.nan),
            "rsi_spread": to_float(t["RSISpread"]),
            "price_spread_atr14": to_float(t["PriceSpreadATR14"]),
            "min_prom_atr14": to_float(t["MinPromATR14"]),
            "gap_symmetry": to_float(t["GapSymmetry"]),
        }

    # Winning pool strictly for 1-to-5 matched controls (closed winning setups, FinalEvent != STOP, FinalProfit > 0)
    win_sids = [
        sid for sid in range(1, 5743)
        if labels_by_sid[sid]["IsCensored"] != "1"
        and labels_by_sid[sid]["FinalEvent"] != "STOP"
        and Decimal(labels_by_sid[sid]["FinalProfit"]) > 0
    ]
    # Standardize matching covariates (year, atr_pct, m15_adx)
    yr_std = float(np.nanstd([pre_profile[s]["year"] for s in win_sids])) or 1.0
    ap_std = float(np.nanstd([pre_profile[s]["atr_pct"] for s in win_sids])) or 1.0
    adx_std = float(np.nanstd([pre_profile[s]["m15_adx"] for s in win_sids])) or 1.0

    def find_5_matched_winners(sid: int) -> List[int]:
        p = pre_profile[sid]
        # Tier 1: exact Direction + PivotScale + Session; fallback relax Session then Scale if < 5
        for tier in (0, 1, 2):
            cands = []
            for ws in win_sids:
                wp = pre_profile[ws]
                if wp["is_buy"] != p["is_buy"]:
                    continue
                if tier == 0 and (wp["scale"] != p["scale"] or wp["session"] != p["session"]):
                    continue
                if tier == 1 and wp["scale"] != p["scale"]:
                    continue
                dy = (wp["year"] - p["year"]) / yr_std
                da = 0.0 if (np.isnan(wp["atr_pct"]) or np.isnan(p["atr_pct"])) else (wp["atr_pct"] - p["atr_pct"]) / ap_std
                dx = 0.0 if (np.isnan(wp["m15_adx"]) or np.isnan(p["m15_adx"])) else (wp["m15_adx"] - p["m15_adx"]) / adx_std
                dist = math.sqrt(1.5 * dy * dy + da * da + dx * dx)
                cands.append((dist, ws))
            if len(cands) >= 5:
                cands.sort()
                return [x[1] for x in cands[:5]]
        return []

    forensic_rows: List[Dict] = []
    matched_control_pairs: List[Dict] = []
    paired_diffs = defaultdict(list)

    for sid in sorted(target_sids):
        lb = labels_by_sid[sid]
        f = feats_by_sid[sid]
        t = tds_by_sid[sid]
        g = gann_by_sid[sid]
        pp = pre_profile[sid]
        is_so = (sid == 5742)
        direction = t["Side"]
        is_buy = (direction == "BUY")
        sgn = 1.0 if is_buy else -1.0
        lgs = legs_by_sid[sid]
        close_ts = "2025.10.27 11:36:00" if is_so else lb["CloseTime"]

        # Journal 3-decimal MT5 Deal PnL & non-price residual
        ev_deal_pnl = Decimal("0")
        ev_vol = Decimal("0")
        ev_ov_legs = 0
        deal_summary = []
        for pr in lgs:
            pt = int(pr["PositionID"])
            ed, xd = entry_deals[pt], exit_deals[pt]
            v = ed["vol"]
            lp = ((xd["px"] - ed["px"]) if is_buy else (ed["px"] - xd["px"])) * v * CONTRACT_SIZE
            lp = round_half_up_2(lp)
            ev_deal_pnl += lp
            ev_vol += v
            if ed["ts"][:10] != xd["ts"][:10]:
                ev_ov_legs += 1
            deal_summary.append(f"L{pr['StepNo']}:{v:.2f}@{ed['px']:.3f}->{xd['px']:.3f}")

        ev_real = Decimal("-242.57") if is_so else Decimal(lb["FinalProfit"]).quantize(Decimal("0.01"))
        ev_res = (ev_real - ev_deal_pnl).quantize(Decimal("0.01"))

        # Speed to each step (strictly post-entry execution forensics!)
        t_s1 = lb["Step1FillTime"]
        t_s2 = lb.get("Step2Time", "")
        t_s3 = lb.get("Step3Time", "")
        t_s4 = lb.get("Step4Time", "")
        t_s5 = lb.get("Step5Time", "")
        m_12 = minutes_between(t_s1, t_s2)
        m_23 = minutes_between(t_s2, t_s3)
        m_34 = minutes_between(t_s3, t_s4)
        m_45 = minutes_between(t_s4, t_s5)
        last_step_t = t_s5 or t_s4 or t_s3 or t_s2 or t_s1
        m_last_stop = minutes_between(last_step_t, close_ts)
        tot_dur_min = minutes_between(t_s1, close_ts)

        # Post-entry market regime change (Step 1 vs Last Opened Step from PositionOpenDataset — FORENSICS ONLY!)
        p_first, p_last = lgs[0], lgs[-1]
        d_m15_adx = to_float(p_last["M15_ADX"]) - to_float(p_first["M15_ADX"])
        d_h1_adx = to_float(p_last["H1_ADX"]) - to_float(p_first["H1_ADX"])
        d_m15_atr_pct = to_float(p_last["M15_ATR_PCT_PRICE"]) - to_float(p_first["M15_ATR_PCT_PRICE"])
        d_h1_di_al = to_float(p_last["H1_DI_ALIGNED"]) - to_float(p_first["H1_DI_ALIGNED"])
        d_mtf_ema = to_float(p_last["MTF_EMA200_Align"]) - to_float(p_first["MTF_EMA200_Align"])
        d_m15_bbw = to_float(p_last["M15_BB_WIDTH_ATR"]) - to_float(p_first["M15_BB_WIDTH_ATR"])

        # Margin rejections during setup
        rej = [mr for mr in margin_rejects if t_s1 <= mr["ts"] <= close_ts]

        # 5 Matched successful trades
        matched_wins = find_5_matched_winners(sid)
        mw_metrics = {}
        for mk in ("emas_ag_pct", "gann_aligned_6", "h1_di_aligned", "h4_roc10_aligned", "h4_rsi_aligned", "m1_atr_regime", "spread_to_d", "quality_score", "rsi_spread"):
            vals = [pre_profile[ws][mk] for ws in matched_wins if not np.isnan(pre_profile[ws][mk])]
            mw_mean = float(np.mean(vals)) if vals else np.nan
            mw_metrics[mk] = mw_mean
            if not np.isnan(pp[mk]) and not np.isnan(mw_mean):
                paired_diffs[mk].append(pp[mk] - mw_mean)

        for rank_i, ws in enumerate(matched_wins, 1):
            wlb = labels_by_sid[ws]
            matched_control_pairs.append(
                {
                    "StopSetupID": sid,
                    "ControlRank": rank_i,
                    "ControlWinSetupID": ws,
                    "Direction": direction,
                    "StopScale": t["PivotScale"],
                    "ControlScale": pre_profile[ws]["scale"],
                    "StopYear": int(pp["year"]),
                    "ControlYear": int(pre_profile[ws]["year"]),
                    "ControlMaxStep": int(wlb["MaxStep"]),
                    "ControlProfit_USD": f"{Decimal(wlb['FinalProfit']):.2f}",
                    "Stop_EMAsAgainstPct": f"{pp['emas_ag_pct']:.1f}",
                    "Control_EMAsAgainstPct": f"{pre_profile[ws]['emas_ag_pct']:.1f}",
                    "Stop_GannAligned6": int(pp["gann_aligned_6"]),
                    "Control_GannAligned6": int(pre_profile[ws]["gann_aligned_6"]),
                    "Stop_H1DIAligned": f"{pp['h1_di_aligned']:.2f}",
                    "Control_H1DIAligned": f"{pre_profile[ws]['h1_di_aligned']:.2f}",
                }
            )

        # Build 6-TF Gann compact state
        gann_cols = {}
        for tf in TFS_6:
            gr = g.get(tf, {})
            ok = gr.get("Valid") == "1"
            gann_cols[f"Gann_{tf}_Fan"] = ("BULL" if gr.get("PrimaryFanBullish") == "1" else "BEAR") if ok else "NA"
            gann_cols[f"Gann_{tf}_Abv1x1"] = gr.get("Above1x1", "") if ok else ""
            gann_cols[f"Gann_{tf}_Dist1x1ATR"] = f"{to_float(gr.get('SignedDistance1x1ATR')):.2f}" if ok else ""
            gann_cols[f"Gann_{tf}_Zone"] = gr.get("Zone", "") if ok else ""

        def _fmt(v, nd=2):
            return "" if (v is None or (isinstance(v, float) and np.isnan(v))) else f"{v:.{nd}f}"

        row = {
            "SetupID": sid,
            "EventType": "BROKER_STOP_OUT" if is_so else "EA_ACCOUNT_STOP",
            "Direction": direction,
            "EntryTime": t_s1,
            "CloseTime": close_ts,
            "EntryYear": int(pp["year"]),
            "Session": f["Session"],
            "EntryHour": int(to_float(f["EntryHour"])),
            "MaxStep": int(lb["MaxStep"]),
            "TotalVolume": f"{ev_vol:.2f}",
            "PivotScale": t["PivotScale"],
            "MatchType": t["MatchType"],
            # P1/P2/P3 & Divergence quality (PRE_ENTRY)
            "P1Time": t["P1Time"], "P2Time": t["P2Time"], "P3Time": t["P3Time"],
            "P1Price": t["P1Price"], "P2Price": t["P2Price"], "P3Price": t["P3Price"],
            "P1RSI": _fmt(to_float(t["P1RSI"]), 2), "P2RSI": _fmt(to_float(t["P2RSI"]), 2), "P3RSI": _fmt(to_float(t["P3RSI"]), 2),
            "Gap12": t["Gap12"], "Gap23": t["Gap23"], "Span": t["Span"],
            "GapSymmetry": _fmt(pp["gap_symmetry"], 3),
            "PriceSpreadATR14": _fmt(pp["price_spread_atr14"], 3),
            "RSISpread": _fmt(pp["rsi_spread"], 2),
            "MinPromATR14": _fmt(pp["min_prom_atr14"], 3),
            "QualityScore": _fmt(pp["quality_score"], 2),
            # Trend, EMA20/50/100/200 & Oscillators (PRE_ENTRY)
            "ATRDistance_USD": f"{pp['atr_usd']:.3f}",
            "ATRDistance_Pct": _fmt(pp["atr_pct"], 4),
            "SpreadToLadderD": _fmt(pp["spread_to_d"], 4),
            "EMAsAgainst_Count": int(pp["emas_ag_cnt"]),
            "EMAsValid_Count": int(pp["emas_val_cnt"]),
            "EMAsAgainst_Pct": _fmt(pp["emas_ag_pct"], 1),
            "TrendAgainstCount": f["TrendAgainstCount"],
            "DI_AgainstCount": f["DI_AgainstCount"],
            "MTFEMA200Align": f["MTFEMA200Align"],
            "MTFDIAlign": f["MTFDIAlign"],
            "M1_RSI": _fmt(to_float(f["M1_RSI"]), 2),
            "M1_ATRRegime": _fmt(pp["m1_atr_regime"], 3),
            "M1_BB_Width_ATR": _fmt(to_float(f["M1_BB_Width_ATR"]), 3),
            "M15_RSI": _fmt(to_float(f["M15_RSI"]), 2),
            "M15_ADX": _fmt(pp["m15_adx"], 2),
            "M15_ADXSlope5": _fmt(to_float(f["M15_ADXSlope5"]), 2),
            "M15_DI_Aligned": _fmt(to_float(f["M15_DI_Aligned"]), 2),
            "M15_CCI": _fmt(to_float(f["M15_CCI"]), 1),
            "M15_BB_Width_ATR": _fmt(to_float(f["M15_BB_Width_ATR"]), 3),
            "M15_EMAOrder": f["M15_EMAOrder"],
            "H1_RSI": _fmt(to_float(f["H1_RSI"]), 2),
            "H1_ADX": _fmt(pp["h1_adx"], 2),
            "H1_ADXSlope5": _fmt(to_float(f["H1_ADXSlope5"]), 2),
            "H1_DI_Aligned": _fmt(pp["h1_di_aligned"], 2),
            "H1_CCI": _fmt(to_float(f["H1_CCI"]), 1),
            "H1_EMA200DistATR": _fmt(to_float(f["H1_EMA200DistATR"]), 2),
            "H1_EMAOrder": f["H1_EMAOrder"],
            "H4_RSI": _fmt(to_float(f["H4_RSI"]), 2),
            "H4_ADX": _fmt(to_float(f["H4_ADX"]), 2),
            "H4_DI_Aligned": _fmt(pp["h4_di_aligned"], 2),
            "H4_ROC10_Aligned": _fmt(pp["h4_roc10_aligned"], 3),
            "H4_EMA200DistATR": _fmt(to_float(f["H4_EMA200DistATR"]), 2),
            "H4_EMAOrder": f["H4_EMAOrder"],
            # Gann 6-TF Summary (PRE_ENTRY)
            "GannAligned_6": int(pp["gann_aligned_6"]),
            "GannAbove1x1Aligned_6": int(pp["gann_abv1x1_aligned_6"]),
            **gann_cols,
            # Execution Speed & Post-Entry Regime Change (POST_ENTRY_FORENSIC_ONLY!)
            "POST_Min_S1_to_S2": _fmt(m_12, 1),
            "POST_Min_S2_to_S3": _fmt(m_23, 1),
            "POST_Min_S3_to_S4": _fmt(m_34, 1),
            "POST_Min_S4_to_S5": _fmt(m_45, 1),
            "POST_Min_LastStep_to_Stop": _fmt(m_last_stop, 1),
            "POST_TotalHoldMinutes": _fmt(tot_dur_min, 1),
            "POST_Delta_M15_ADX": _fmt(d_m15_adx, 2),
            "POST_Delta_H1_ADX": _fmt(d_h1_adx, 2),
            "POST_Delta_M15_ATR_Pct": _fmt(d_m15_atr_pct, 4),
            "POST_Delta_H1_DI_Aligned": _fmt(d_h1_di_al, 2),
            "POST_Delta_MTF_EMA200_Align": _fmt(d_mtf_ema, 2),
            "POST_Delta_M15_BBWidthATR": _fmt(d_m15_bbw, 3),
            # Exact MT5 Journal Deals, Costs & Margin
            "OvernightLegCount": ev_ov_legs,
            "DealPricePnL_USD": f"{ev_deal_pnl:.2f}",
            "RealizedPnL_USD": f"{ev_real:.2f}",
            "NonPriceResidual_SwapUSD": f"{ev_res:.2f}",
            "MarginRejectionsDuringSetup": len(rej),
            "StopLogLine": 3139504 if is_so else acct_stop_by_sid[sid]["line_no"],
            "MT5Deals_3Dec": " | ".join(deal_summary),
            # 5 Matched Winners Comparison
            "Matched5WinSetupIDs": ";".join(str(x) for x in matched_wins),
            "Diff_vs_5Wins_EMAsAgainstPct": _fmt(pp["emas_ag_pct"] - mw_metrics["emas_ag_pct"], 2),
            "Diff_vs_5Wins_GannAligned6": _fmt(pp["gann_aligned_6"] - mw_metrics["gann_aligned_6"], 2),
            "Diff_vs_5Wins_H1_DI_Aligned": _fmt(pp["h1_di_aligned"] - mw_metrics["h1_di_aligned"], 2),
            "Diff_vs_5Wins_H4_ROC10_Aligned": _fmt(pp["h4_roc10_aligned"] - mw_metrics["h4_roc10_aligned"], 3),
            "Diff_vs_5Wins_M1_ATRRegime": _fmt(pp["m1_atr_regime"] - mw_metrics["m1_atr_regime"], 3),
            "Diff_vs_5Wins_SpreadToD": _fmt(pp["spread_to_d"] - mw_metrics["spread_to_d"], 4),
            "Diff_vs_5Wins_QualityScore": _fmt(pp["quality_score"] - mw_metrics["quality_score"], 2),
            # Screenshot Link
            "ScreenshotPath": ss_path_by_sid.get(sid, "NONE_BROKER_STOP_OUT"),
        }
        row["FailureArchetype"] = classify_stop_archetype(row)
        forensic_rows.append(row)

    write_csv(out_dir / "setup_forensics_96_stops.csv", forensic_rows)
    write_csv(out_dir / "stop_96_vs_480_matched_winners.csv", matched_control_pairs)

    # Paired Wilcoxon tests across the 96 Stop vs 5-Matched-Winners pairs
    wilcoxon_stats = {}
    for mk, diffs in paired_diffs.items():
        arr = np.array(diffs, dtype=np.float64)
        nz = arr[arr != 0]
        p_val = float(wilcoxon(nz).pvalue) if len(nz) >= 10 else float("nan")
        wilcoxon_stats[mk] = {
            "n_pairs": len(arr),
            "mean_stop_minus_5wins": round(float(np.mean(arr)), 4),
            "median_stop_minus_5wins": round(float(np.median(arr)), 4),
            "wilcoxon_p": round(p_val, 5),
        }

    # Post-entry escalation summary across all 96 stops
    def _post_med(col):
        vals = [float(r[col]) for r in forensic_rows if r[col] != ""]
        return round(float(np.median(vals)), 3) if vals else None

    archetype_counts = Counter(r["FailureArchetype"] for r in forensic_rows)
    summary = {
        "events_analyzed": len(forensic_rows),
        "matched_control_pairs": len(matched_control_pairs),
        "controls_per_stop": 5,
        "deal_price_pnl_usd": f"{sum(Decimal(r['DealPricePnL_USD']) for r in forensic_rows):.2f}",
        "realized_pnl_usd": f"{sum(Decimal(r['RealizedPnL_USD']) for r in forensic_rows):.2f}",
        "non_price_swap_usd": f"{sum(Decimal(r['NonPriceResidual_SwapUSD']) for r in forensic_rows):.2f}",
        "failure_archetypes": dict(archetype_counts.most_common()),
        "step_speed_medians_minutes": {
            "S1_to_S2": _post_med("POST_Min_S1_to_S2"),
            "S2_to_S3": _post_med("POST_Min_S2_to_S3"),
            "S3_to_S4": _post_med("POST_Min_S3_to_S4"),
            "S4_to_S5": _post_med("POST_Min_S4_to_S5"),
            "LastStep_to_Stop": _post_med("POST_Min_LastStep_to_Stop"),
            "TotalHoldMinutes": _post_med("POST_TotalHoldMinutes"),
        },
        "post_entry_regime_escalation_medians": {
            "Delta_M15_ADX": _post_med("POST_Delta_M15_ADX"),
            "Delta_H1_ADX": _post_med("POST_Delta_H1_ADX"),
            "Delta_H1_DI_Aligned": _post_med("POST_Delta_H1_DI_Aligned"),
            "Delta_MTF_EMA200_Align": _post_med("POST_Delta_MTF_EMA200_Align"),
            "Delta_M15_BBWidthATR": _post_med("POST_Delta_M15_BBWidthATR"),
        },
        "paired_wilcoxon_stop96_vs_matched5wins": wilcoxon_stats,
        "screenshots_178_audit": ss_summary,
    }
    with open(out_dir / "part1_stop_forensics_summary.json", "w", encoding="utf-8") as jf:
        json.dump(summary, jf, indent=2)
    return summary


def main() -> int:
    verify_mq5_untouched()
    ap = argparse.ArgumentParser()
    ap.add_argument("--file2-root", type=Path, default=FILE2_ROOT_DEFAULT)
    ap.add_argument("--out-dir", type=Path, default=OUT_DIR_DEFAULT)
    args = ap.parse_args()
    s = run_part1(args.file2_root, args.out_dir)
    print(json.dumps(s, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
