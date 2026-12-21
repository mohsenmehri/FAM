"""Shared deterministic loaders, fixed #5742 ground-truth, MQ5 verifier, and stats utilities for Phase 3.1."""
from __future__ import annotations

import csv
import hashlib
import json
import math
from datetime import datetime
from decimal import Decimal, ROUND_HALF_UP
from pathlib import Path
from typing import Dict, List, Optional, Sequence, Tuple

import numpy as np

REPO_ROOT = Path(__file__).resolve().parents[2]
FILE2_ROOT_DEFAULT = Path("/tmp/fam_file2")
RUN_DIR_REL = Path("Files/FAM_Runs/20140103_000000_T421755000_U889_A42298BB9_XAUUSD_PERIOD_M1")
OUT_DIR_DEFAULT = REPO_ROOT / "reports" / "phase3_1_revalidation"

EXPECTED_MQ5_SHA256_4BF0B86 = "404395df322edca8c21ad70188f13cb0bec0f306181acc1ff140bdc94b374692"
CONTRACT_SIZE = Decimal("100")
ACCOUNT_STOP_BUDGET_USD = 300.0

TFS_6 = ("M1", "M5", "M15", "M30", "H1", "H4")
TFS_5 = ("M1", "M5", "M15", "H1", "H4")
SCALE_MAP = {"SUPER_MINOR": 1.0, "MINOR": 2.0, "MID_MAJOR": 3.0, "MAJOR": 4.0}

# Exact #5742 verified ground truth from 20261221.log (L3139504..L3139516) + RX_Labels
SETUP_5742_VERIFIED = {
    "setup_id": 5742,
    "direction": "BUY",
    "entry_time": "2025.10.27 08:09:00",
    "close_time": "2025.10.27 11:36:00",
    "hold_min": 207.0,
    "max_step": 4,
    "close_reason": "BROKER_STOP_OUT",
    "net_pnl": -242.57,
    "rx_mfe_money": 3.00,
    "rx_mae_money": 297.63,
    "rx_max_dd_money": 300.63,
    "stop_out_margin_pct": 17.19,
    "journal_lines": "20261221.log:L3139504..L3139516",
}


def verify_mq5_untouched(repo_root: Path = REPO_ROOT) -> str:
    mq5 = repo_root / "deliverables" / "FAM_v9_243_phase_2_3_3_exact_pattern_integrity.mq5"
    sha = hashlib.sha256(mq5.read_bytes()).hexdigest()
    assert sha == EXPECTED_MQ5_SHA256_4BF0B86, f"MQ5 altered! {sha} != {EXPECTED_MQ5_SHA256_4BF0B86}"
    return sha


def get_run_dir(file2_root: Path = FILE2_ROOT_DEFAULT) -> Path:
    return file2_root / RUN_DIR_REL


def get_journal_path(file2_root: Path = FILE2_ROOT_DEFAULT) -> Path:
    return file2_root / "Files" / "20261221.log"


def read_csv_skip_sep(path: Path, delimiter: str = ",") -> List[Dict[str, str]]:
    with open(path, "r", encoding="utf-8-sig", newline="") as f:
        first = f.readline()
        if not first.lower().startswith("sep="):
            f.seek(0)
        return list(csv.DictReader(f, delimiter=delimiter))


def write_csv(path: Path, rows: List[Dict], fieldnames: Optional[List[str]] = None) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    if not rows:
        if fieldnames:
            with open(path, "w", encoding="utf-8", newline="") as f:
                csv.DictWriter(f, fieldnames=fieldnames).writeheader()
        return
    cols = fieldnames or list(rows[0].keys())
    with open(path, "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=cols)
        w.writeheader()
        w.writerows(rows)


def write_json(path: Path, payload: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(payload, f, indent=2, ensure_ascii=False)


def to_float(v: object) -> float:
    if v is None:
        return np.nan
    s = str(v).strip()
    if s == "" or s in ("NaN", "nan", "EMPTY_VALUE", "-999999", "-999999.000000", "2147483647"):
        return np.nan
    try:
        x = float(s)
        if not math.isfinite(x) or abs(x) > 1e12 or x <= -999990.0:
            return np.nan
        return x
    except ValueError:
        return np.nan


def fmt(v: object, nd: int = 4) -> str:
    if v is None:
        return ""
    if isinstance(v, (float, np.floating)):
        if math.isnan(float(v)) or math.isinf(float(v)):
            return ""
        return f"{float(v):.{nd}f}"
    return str(v)


def parse_mt5_dt(s: str) -> Optional[datetime]:
    s = (s or "").strip()
    if not s or s.startswith("1970."):
        return None
    for fmt_str in ("%Y.%m.%d %H:%M:%S", "%Y.%m.%d %H:%M"):
        try:
            return datetime.strptime(s, fmt_str)
        except ValueError:
            pass
    return None


def minutes_between(t1: str, t2: str) -> float:
    d1, d2 = parse_mt5_dt(t1), parse_mt5_dt(t2)
    if d1 is None or d2 is None:
        return np.nan
    return (d2 - d1).total_seconds() / 60.0


def round_half_up_2(val: Decimal) -> Decimal:
    return val.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def wilson_ci(k: int, n: int, z: float = 1.959963984540054) -> Tuple[float, float, float]:
    if n <= 0:
        return (np.nan, np.nan, np.nan)
    p = k / n
    denom = 1.0 + z * z / n
    center = (p + z * z / (2.0 * n)) / denom
    half = z * math.sqrt((p * (1.0 - p) + z * z / (4.0 * n)) / n) / denom
    return (p, max(0.0, center - half), min(1.0, center + half))


def empirical_mc_p(n_ge: int, n_sim: int) -> float:
    """Phipson & Smyth (2010) exact upper-tail Monte Carlo p-value: (k + 1) / (B + 1). Never 0."""
    assert n_sim >= 1
    return float((int(n_ge) + 1) / (int(n_sim) + 1))


def bh_fdr(pvals: Sequence[float]) -> List[float]:
    """Benjamini-Hochberg step-up FDR q-values preserving input order."""
    m = len(pvals)
    if m == 0:
        return []
    indexed = sorted(enumerate(pvals), key=lambda x: (math.isnan(x[1]), x[1]))
    valid_m = sum(1 for _, p in indexed if not math.isnan(p))
    q = [math.nan] * m
    if valid_m == 0:
        return q
    running_min = 1.0
    for rank_rev in range(valid_m, 0, -1):
        orig_idx, p = indexed[rank_rev - 1]
        val = min(running_min, p * valid_m / rank_rev)
        running_min = min(1.0, val)
        q[orig_idx] = running_min
    return q


def holm_bonferroni(pvals: Sequence[float]) -> List[float]:
    """Holm-Bonferroni step-down adjusted p-values preserving input order."""
    m = len(pvals)
    if m == 0:
        return []
    indexed = sorted(enumerate(pvals), key=lambda x: (math.isnan(x[1]), x[1]))
    valid_m = sum(1 for _, p in indexed if not math.isnan(p))
    adj = [math.nan] * m
    if valid_m == 0:
        return adj
    running_max = 0.0
    for rank in range(valid_m):
        orig_idx, p = indexed[rank]
        val = min(1.0, max(running_max, p * (valid_m - rank)))
        running_max = val
        adj[orig_idx] = val
    return adj


def bonferroni(pvals: Sequence[float]) -> List[float]:
    valid_m = sum(1 for p in pvals if not math.isnan(p))
    return [min(1.0, p * valid_m) if not math.isnan(p) else math.nan for p in pvals]


def calc_pnl_stats(pnls: np.ndarray) -> Tuple[float, float, float]:
    if len(pnls) == 0:
        return 0.0, 0.0, 0.0
    net = float(np.sum(pnls))
    gp = float(np.sum(pnls[pnls > 0]))
    gl = float(-np.sum(pnls[pnls < 0]))
    pf = (gp / gl) if gl > 0 else (99.99 if gp > 0 else 0.0)
    eq = np.cumsum(pnls)
    peak = np.maximum.accumulate(np.concatenate(([0.0], eq)))[1:]
    dd = float(np.max(peak - eq)) if len(eq) else 0.0
    return net, pf, dd


def compute_emas_against_24(f: Dict[str, str], sig_close: float, is_buy: bool) -> Tuple[int, int]:
    if np.isnan(sig_close):
        return (0, 0)
    against = 0
    valid = 0
    for tf in TFS_6:
        if f.get(f"{tf}_Valid") != "1":
            continue
        for p in ("EMA20", "EMA50", "EMA100", "EMA200"):
            ev = to_float(f.get(f"{tf}_{p}"))
            if np.isnan(ev) or ev <= 0:
                continue
            valid += 1
            if (is_buy and ev > sig_close) or ((not is_buy) and ev < sig_close):
                against += 1
    return (against, valid)


def extract_features_91(
    f: Dict[str, str],
    t: Dict[str, str],
    g: Dict[str, Dict[str, str]],
) -> Dict[str, float]:
    """Exact 91 features from Phase 3 (plus atr_distance_usd excluded from primary models)."""
    is_buy = 1.0 if t["Side"] == "BUY" else 0.0
    sgn = 1.0 if is_buy == 1.0 else -1.0
    sig_close = to_float(t["SignalBarClose"])
    atr_d = to_float(f["ATRDistance"])
    m1_ema200 = to_float(f["M1_EMA200"])
    span_val = to_float(t["Span"])
    entry_hr = to_float(f["EntryHour"])
    emas_ag, emas_val = compute_emas_against_24(f, sig_close, is_buy == 1.0)

    d: Dict[str, float] = {
        "is_buy": is_buy,
        "atr_distance_usd": atr_d,
        "atr_distance_pct": (atr_d / sig_close) if (sig_close and sig_close > 0 and not np.isnan(atr_d)) else np.nan,
        "pivot_scale_ord": SCALE_MAP.get(t["PivotScale"], np.nan),
        "is_exact_match": 1.0 if t["TradingPatternExactMatch"] == "1" else 0.0,
        "span_log": math.log1p(max(0.0, span_val)) if not np.isnan(span_val) else np.nan,
        "gap_symmetry": to_float(t["GapSymmetry"]),
        "price_spread_atr14": to_float(t["PriceSpreadATR14"]),
        "rsi_spread": to_float(t["RSISpread"]),
        "min_prom_atr14": to_float(t["MinPromATR14"]),
        "p3_rsi_aligned": (to_float(t["P3RSI"]) - 50.0) * sgn,
        "entry_hour_sin": math.sin(2.0 * math.pi * entry_hr / 24.0) if not np.isnan(entry_hr) else np.nan,
        "entry_hour_cos": math.cos(2.0 * math.pi * entry_hr / 24.0) if not np.isnan(entry_hr) else np.nan,
        "is_london": to_float(f["IsLondon"]),
        "is_newyork": to_float(f["IsNewYork"]),
        "is_asia": to_float(f["IsAsia"]),
        "is_overlap": to_float(f["IsOverlap"]),
        "spread_to_ladder_d": to_float(f["SpreadToLadderD"]),
        "signal_clv_aligned": to_float(f["SignalCLV"]) * sgn,
        "candle_atr_norm": to_float(f["CandleATRNorm"]),
        "counter_m1_ema200_pre": (
            (1.0 if sig_close <= m1_ema200 else 0.0)
            if is_buy == 1.0
            else (1.0 if sig_close >= m1_ema200 else 0.0)
        ) if (not np.isnan(m1_ema200) and not np.isnan(sig_close)) else np.nan,
        "emas_against_ratio_24": (emas_ag / emas_val) if emas_val > 0 else np.nan,
        "mtf_ema200_align": to_float(f["MTFEMA200Align"]),
        "mtf_di_align": to_float(f["MTFDIAlign"]),
        "trend_against_count": to_float(f["TrendAgainstCount"]),
        "trend_with_count": to_float(f["TrendWithCount"]),
        "di_against_count": to_float(f["DI_AgainstCount"]),
        "di_with_count": to_float(f["DI_WithCount"]),
        "gann_aligned_count": sum(
            1.0
            for tf in TFS_6
            if g.get(tf) and g[tf].get("Valid") == "1" and ((g[tf]["PrimaryFanBullish"] == "1") == (is_buy == 1.0))
        ),
        "gann_above1x1_aligned_count": sum(
            1.0
            for tf in TFS_6
            if g.get(tf) and g[tf].get("Valid") == "1" and ((g[tf]["Above1x1"] == "1") == (is_buy == 1.0))
        ),
        "h1_candle_dir_aligned": to_float(f["H1_EntryCandleDir"]) * sgn,
        "h4_candle_dir_aligned": to_float(f["H4_EntryCandleDir"]) * sgn,
    }
    for tf in TFS_5:
        atr_tf = to_float(f[f"{tf}_ATR"])
        d[f"{tf}_atr_pct"] = (atr_tf / sig_close) if (sig_close and sig_close > 0 and not np.isnan(atr_tf)) else np.nan
        d[f"{tf}_adx"] = to_float(f[f"{tf}_ADX"])
        d[f"{tf}_adx_slope5"] = to_float(f[f"{tf}_ADXSlope5"])
        d[f"{tf}_di_aligned"] = to_float(f[f"{tf}_DI_Aligned"])
        d[f"{tf}_rsi_aligned"] = (to_float(f[f"{tf}_RSI"]) - 50.0) * sgn
        d[f"{tf}_cci_aligned"] = to_float(f[f"{tf}_CCI"]) * sgn
        d[f"{tf}_ema200_dist_aligned"] = to_float(f[f"{tf}_EMA200DistATR"]) * sgn
        d[f"{tf}_atr_regime"] = to_float(f[f"{tf}_ATRRegime"])
        d[f"{tf}_roc10_aligned"] = to_float(f[f"{tf}_ROC10_ATR"]) * sgn
        d[f"{tf}_bb_width_atr"] = to_float(f[f"{tf}_BB_Width_ATR"])
        d[f"{tf}_bb_pos_aligned"] = (to_float(f[f"{tf}_BB_Position"]) - 0.5) * sgn
        gr = g.get(tf)
        d[f"{tf}_gann_dist_aligned"] = (
            to_float(gr["SignedDistance1x1ATR"]) * sgn
            if (gr and gr.get("Valid") == "1")
            else np.nan
        )
    return d


def load_gann_by_signal(run_dir: Path) -> Dict[str, Dict[str, Dict[str, str]]]:
    path = (
        run_dir
        / "FAM_MT5Research_TESTER_123456_XAUUSD_20140103_000000_T421755000_U889_A42298BB9_XAUUSD_PERIOD_M1_GannSignal.csv"
    )
    rows = read_csv_skip_sep(path, ";")
    out: Dict[str, Dict[str, Dict[str, str]]] = {}
    for r in rows:
        sid = r.get("SignalID", "")
        tf = r.get("Timeframe", "")
        if sid and tf:
            out.setdefault(sid, {})[tf] = r
    return out


def load_verified_5742_setups(file2_root: Path = FILE2_ROOT_DEFAULT) -> List[Dict]:
    """
    Canonical Phase 3.1 loader for ALL 5,742 executed setups with P0-1 CORRECTED #5742:
      - #5742 CloseTime = 2025.10.27 11:36:00 (207.0 min, same-day, <4h; NOT 2025.12.22 09:05:32!)
      - #5742 MFEMoney  = 3.00  (from RX_Labels; NOT 0.00)
      - #5742 MAEMoney  = 297.63 (from RX_Labels; positive magnitude, NOT -242.57)
      - #5742 MaxDDMoney= 300.63 (from RX_Labels)
      - #5742 Realized  = -242.57 (verified from 20261221.log L3139504..3139516, 4 BUY legs)
    """
    run_dir = get_run_dir(file2_root)
    rx_feat = {
        int(r["SetupID"]): r
        for r in read_csv_skip_sep(
            run_dir / "RX_XAUUSD_RX_20140103_000000_T421755000_U889_A42298BB9_XAUUSD_PERIOD_M1_Features.csv",
            ",",
        )
    }
    rx_lbl = {
        int(r["SetupID"]): r
        for r in read_csv_skip_sep(
            run_dir / "RX_XAUUSD_RX_20140103_000000_T421755000_U889_A42298BB9_XAUUSD_PERIOD_M1_Labels.csv",
            ",",
        )
    }
    tds_by_setup: Dict[int, Dict[str, str]] = {}
    for r in read_csv_skip_sep(
        run_dir / "FAM_MT5Research_TESTER_123456_XAUUSD_20140103_000000_T421755000_U889_A42298BB9_XAUUSD_PERIOD_M1_TradingDivergenceSignals.csv",
        ";",
    ):
        if r.get("WasExecuted") == "1" and r.get("SetupID", "").isdigit():
            tds_by_setup[int(r["SetupID"])] = r
    gann_by_sig = load_gann_by_signal(run_dir)

    pos_steps: Dict[int, List[Dict[str, str]]] = {}
    for r in read_csv_skip_sep(run_dir / "PositionOpenDataset_XAUUSD.csv", ","):
        pos_steps.setdefault(int(r["SetupID"]), []).append(r)

    records: List[Dict] = []
    for sid in sorted(rx_feat.keys()):
        f = rx_feat[sid]
        s = rx_lbl[sid]
        t = tds_by_setup[sid]
        sig_id = t.get("SignalID", "")
        gmap = gann_by_sig.get(sig_id, {})

        entry_time_str = s.get("Step1FillTime") or f.get("Step1FillTime") or t.get("SignalTime", "")
        entry_dt = parse_mt5_dt(entry_time_str)
        year = entry_dt.year if entry_dt else int(entry_time_str[:4])

        if s.get("FinalEvent") != "EOT_OPEN":
            close_time_str = s.get("CloseTime", "")
            close_dt = parse_mt5_dt(close_time_str)
            max_step = int(s["MaxStep"])
            close_reason = s.get("FinalEvent", "")
            stop_subtype = "ACCOUNT_STOP" if close_reason == "STOP" else "NON_STOP"
            net_pnl = float(s["FinalProfit"])
            is_stop = 1 if close_reason == "STOP" else 0
            hold_min = minutes_between(entry_time_str, close_time_str)
            mfe_money = float(s.get("MFEMoney", "0") or "0")
            mae_money = float(s.get("MAEMoney", "0") or "0")
            max_dd_money = float(s.get("MaxDDMoney", "0") or "0")
            direction = (t.get("Side") or f.get("Side") or "").upper()
        else:
            assert sid == 5742, f"Unexpected EOT_OPEN row for SetupID={sid}"
            close_time_str = SETUP_5742_VERIFIED["close_time"]
            close_dt = parse_mt5_dt(close_time_str)
            max_step = int(s["MaxStep"])
            assert max_step == 4
            close_reason = "BROKER_STOP_OUT"
            stop_subtype = "BROKER_STOP_OUT"
            net_pnl = SETUP_5742_VERIFIED["net_pnl"]
            is_stop = 1
            hold_min = minutes_between(entry_time_str, close_time_str)
            assert abs(hold_min - 207.0) < 1e-6, f"Unexpected #5742 hold_min={hold_min}"
            # Preserve REAL RX_Labels MFE/MAE/MaxDD!
            mfe_money = float(s["MFEMoney"])
            mae_money = float(s["MAEMoney"])
            max_dd_money = float(s["MaxDDMoney"])
            assert abs(mfe_money - 3.00) < 1e-6
            assert abs(mae_money - 297.63) < 1e-6
            assert abs(max_dd_money - 300.63) < 1e-6
            direction = (t.get("Side") or "BUY").upper()
            assert direction == "BUY"

        feats = extract_features_91(f, t, gmap)
        records.append({
            "setup_id": sid,
            "signal_id": sig_id,
            "direction": direction,
            "entry_time": entry_time_str,
            "entry_dt": entry_dt,
            "close_time": close_time_str,
            "close_dt": close_dt,
            "same_day": 1 if (entry_dt and close_dt and entry_dt.date() == close_dt.date()) else 0,
            "year": year,
            "close_year": close_dt.year if close_dt else year,
            "max_step": max_step,
            "close_reason": close_reason,
            "stop_subtype": stop_subtype,
            "net_pnl": net_pnl,
            "hold_min": hold_min,
            "mfe_money": mfe_money,
            "mae_money": mae_money,
            "max_dd_money": max_dd_money,
            "y_step4": 1 if max_step >= 4 else 0,
            "y_step5": 1 if max_step >= 5 else 0,
            "y_stop": is_stop,
            "y_account_stop": 1 if stop_subtype == "ACCOUNT_STOP" else 0,
            "y_broker_stop_out": 1 if stop_subtype == "BROKER_STOP_OUT" else 0,
            "atr_d": to_float(f.get("ATRDistance")),
            "spread_points_rx": to_float(f.get("SpreadPoints")),
            "spread_entry_pre": to_float(f.get("SpreadEntry")),
            "entry_price": to_float(f.get("FillPrice") or t.get("SignalBarClose")),
            "signal_close": to_float(t.get("SignalBarClose")),
            "pattern_type": t.get("PatternType", ""),
            "pivot_scale": t.get("PivotScale", ""),
            "match_type": t.get("MatchType", ""),
            "features": feats,
            "rx_feat": f,
            "rx_lbl": s,
            "tds": t,
            "gann": gmap,
            "pos_steps": sorted(pos_steps.get(sid, []), key=lambda x: int(x["StepNo"])),
        })

    assert len(records) == 5742
    assert sum(r["y_stop"] for r in records) == 96
    assert sum(r["y_account_stop"] for r in records) == 95
    assert sum(r["y_broker_stop_out"] for r in records) == 1
    assert sum(r["y_step4"] for r in records) == 664
    assert sum(r["y_step5"] for r in records) == 261
    assert round(sum(r["net_pnl"] for r in records), 2) == -9986.08
    return records
