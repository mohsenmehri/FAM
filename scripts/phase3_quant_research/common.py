"""Shared deterministic loaders, exact causality rules, and statistical utilities for Phase 3."""
from __future__ import annotations

import csv
import hashlib
import math
from datetime import datetime
from decimal import Decimal, ROUND_HALF_UP
from pathlib import Path
from typing import Dict, Iterable, List, Optional, Tuple

import numpy as np

REPO_ROOT = Path(__file__).resolve().parents[2]
FILE2_ROOT_DEFAULT = Path("/tmp/fam_file2")
RUN_DIR_REL = Path("Files/FAM_Runs/20140103_000000_T421755000_U889_A42298BB9_XAUUSD_PERIOD_M1")
OUT_DIR_DEFAULT = REPO_ROOT / "reports" / "phase3_quant_research"

EXPECTED_MQ5_SHA256_4BF0B86 = "404395df322edca8c21ad70188f13cb0bec0f306181acc1ff140bdc94b374692"
CONTRACT_SIZE = Decimal("100")

TFS_6 = ("M1", "M5", "M15", "M30", "H1", "H4")
TFS_5 = ("M1", "M5", "M15", "H1", "H4")
SCALE_MAP = {"SUPER_MINOR": 1.0, "MINOR": 2.0, "MID_MAJOR": 3.0, "MAJOR": 4.0}
HORIZONS_8 = ("5m", "10m", "15m", "30m", "60m", "120m", "180m", "240m")
HORIZON_MINUTES = {"5m": 5, "10m": 10, "15m": 15, "30m": 30, "60m": 60, "120m": 120, "180m": 180, "240m": 240}

# Explicit Data Leakage Audit Registry (line-by-line verified against 4bf0b86)
LEAKAGE_AUDIT_REGISTRY = [
    {
        "ColumnOrGroup": "FillPrice / Step1FillPrice",
        "Dataset": "Features.csv / PositionOpenDataset",
        "MQ5_Source_Line": "4bf0b86:L21120..L21315",
        "Timing": "POST_ORDER1_FILL (t >= Step1Fill)",
        "LeakageSeverity": "HIGH (Execution Price)",
        "StatusInPhase3Models": "EXCLUDED",
        "Reason": "Only known after broker executes Order 1 (includes live slippage/tick spread).",
    },
    {
        "ColumnOrGroup": "CounterEMA200",
        "Dataset": "Features.csv",
        "MQ5_Source_Line": "4bf0b86:L16072",
        "Timing": "POST_ORDER1_FILL",
        "LeakageSeverity": "MEDIUM (Uses FillPrice)",
        "StatusInPhase3Models": "EXCLUDED (replaced by counter_m1_ema200_pre from SignalBarClose)",
        "Reason": "Computed inside CaptureEntrySnapshot against FillPrice rather than pre-order SignalBarClose.",
    },
    {
        "ColumnOrGroup": "EMA200EntryBeyondAtEntry / EMA200TPBeyondAtEntry",
        "Dataset": "Features.csv",
        "MQ5_Source_Line": "4bf0b86:L16079..L16080",
        "Timing": "POST_ORDER1_FILL",
        "LeakageSeverity": "MEDIUM (Uses FillPrice & post-fill TP)",
        "StatusInPhase3Models": "EXCLUDED",
        "Reason": "Uses actual Step 1 FillPrice and post-fill TP placement.",
    },
    {
        "ColumnOrGroup": "RoomAgainstATR_H1/H4 & RoomWithATR_H1/H4",
        "Dataset": "Features.csv / PositionOpenDataset",
        "MQ5_Source_Line": "4bf0b86:L16268",
        "Timing": "POST_ORDER1_FILL",
        "LeakageSeverity": "MEDIUM (Uses FillPrice)",
        "StatusInPhase3Models": "EXCLUDED",
        "Reason": "Distance from FillPrice to H1/H4 swing levels computed after Step 1 fill.",
    },
    {
        "ColumnOrGroup": "*_Forming (M5..H4 shift=0 forming bar indicators)",
        "Dataset": "Features.csv",
        "MQ5_Source_Line": "4bf0b86:L16140..L16240",
        "Timing": "UNCLOSED_HIGHER_TF_BAR (shift=0)",
        "LeakageSeverity": "HIGH_RISK (Intra-bar instability / potential replay mismatch)",
        "StatusInPhase3Models": "EXCLUDED",
        "Reason": "Unclosed higher-TF indicators mutate tick-by-tick; strictly shift=1 closed bars are used.",
    },
    {
        "ColumnOrGroup": "Balance / Equity / FreeMargin / Margin",
        "Dataset": "Features.csv / Journal",
        "MQ5_Source_Line": "4bf0b86:L16060..L16068",
        "Timing": "PATH_DEPENDENT_ACCOUNT_STATE",
        "LeakageSeverity": "HIGH (Temporal Proxy / Target Proxy)",
        "StatusInPhase3Models": "EXCLUDED",
        "Reason": "Balance monotonically drifts downward from $10,000 to $13.92 across 2014–2025, leaking calendar time and cumulative stop history.",
    },
    {
        "ColumnOrGroup": "Raw USD Price Levels (SignalBarClose, EMA*, ATR_USD, BB_Upper/Lower)",
        "Dataset": "Features.csv / DS-10 / DS-03",
        "MQ5_Source_Line": "4bf0b86:L16056..L16376",
        "Timing": "PRE_ORDER1 (Non-Stationary Regime Drift)",
        "LeakageSeverity": "REGIME_DRIFT (XAUUSD $1,100 -> $4,067)",
        "StatusInPhase3Models": "EXCLUDED_FROM_PRIMARY (normalized to % of SignalBarClose or ATR multiples; USD tested only as sensitivity)",
        "Reason": "Gold quadrupled from 2014 to 2025; raw USD levels act as a time-index proxy and break frozen training quantiles.",
    },
    {
        "ColumnOrGroup": "Step 2..5 Fill/Indicators & Post-Entry Regime Delta",
        "Dataset": "PositionOpenDataset / StepPlacementResearch / Labels.csv",
        "MQ5_Source_Line": "4bf0b86:L20496..L20569",
        "Timing": "POST_ENTRY (t > Step1Fill)",
        "LeakageSeverity": "CRITICAL_LOOKAHEAD",
        "StatusInPhase3Models": "STRICTLY_FORENSICS_ONLY (Part 1 & Part 5 diagnostics only; 0% in Part 4)",
        "Reason": "Occurs strictly after Order 1 entry; forbidden for entry-time prediction.",
    },
    {
        "ColumnOrGroup": "Boundary-Crossing Open Setups (Entry < Y.01.01 & Close >= Y.01.01 or Censored)",
        "Dataset": "Labels.csv (#2390, #2874, #3406, #4588)",
        "MQ5_Source_Line": "Walk-Forward Split Boundary",
        "Timing": "LABEL_LOOKAHEAD_ACROSS_YEAR_BOUNDARY",
        "LeakageSeverity": "CRITICAL_LABEL_LEAKAGE",
        "StatusInPhase3Models": "STRICTLY_EXCLUDED_FROM_TRAIN_WINDOW",
        "Reason": "Outcome is unknown at Y.01.01 00:00:00 (e.g., #2874 opened Dec 2020 and hit STOP -$300.70 in Jan 2021).",
    },
    {
        "ColumnOrGroup": "In-Sample Threshold Selection / Random Train-Test Split",
        "Dataset": "All Modeling Splits",
        "MQ5_Source_Line": "Modeling Protocol",
        "Timing": "VALIDATION_LEAKAGE",
        "LeakageSeverity": "CRITICAL_VALIDATION_BIAS",
        "StatusInPhase3Models": "PROHIBITED (Strict Expanding Walk-Forward + Training-Only 5-fold OOF Quantiles)",
        "Reason": "Thresholds 5%..30% and preprocessing scalers/imputers are fitted exclusively inside each training window < Y.",
    },
]


def verify_mq5_untouched(repo_root: Path = REPO_ROOT) -> str:
    mq5 = repo_root / "deliverables" / "FAM_v9_243_phase_2_3_3_exact_pattern_integrity.mq5"
    sha = hashlib.sha256(mq5.read_bytes()).hexdigest()
    assert sha == EXPECTED_MQ5_SHA256_4BF0B86, f"MQ5 source altered! {sha} != {EXPECTED_MQ5_SHA256_4BF0B86}"
    return sha


def get_run_dir(file2_root: Path = FILE2_ROOT_DEFAULT) -> Path:
    return file2_root / RUN_DIR_REL


def read_csv_skip_sep(path: Path, delimiter: str = ",") -> List[Dict[str, str]]:
    with open(path, "r", encoding="utf-8-sig", newline="") as f:
        first = f.readline()
        if not first.startswith("sep="):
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


def parse_mt5_dt(s: str) -> Optional[datetime]:
    s = (s or "").strip()
    if not s or s.startswith("1970."):
        return None
    for fmt in ("%Y.%m.%d %H:%M:%S", "%Y.%m.%d %H:%M"):
        try:
            return datetime.strptime(s, fmt)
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
    """Return (proportion, ci_low, ci_high) via Wilson score interval."""
    if n <= 0:
        return (np.nan, np.nan, np.nan)
    p = k / n
    denom = 1.0 + z * z / n
    center = (p + z * z / (2.0 * n)) / denom
    half = z * math.sqrt((p * (1.0 - p) + z * z / (4.0 * n)) / n) / denom
    return (p, max(0.0, center - half), min(1.0, center + half))


def mean_ci_95(arr: np.ndarray) -> Tuple[float, float, float]:
    """Return (mean, ci_low, ci_high) via normal approximation SE (valid for n >= 30)."""
    a = arr[~np.isnan(arr)]
    n = len(a)
    if n == 0:
        return (np.nan, np.nan, np.nan)
    m = float(np.mean(a))
    if n == 1:
        return (m, m, m)
    se = float(np.std(a, ddof=1)) / math.sqrt(n)
    return (m, m - 1.959964 * se, m + 1.959964 * se)


def compute_emas_against_24(f: Dict[str, str], sig_close: float, is_buy: bool) -> Tuple[int, int]:
    """
    Strictly pre-Order-1 EMA stack count matching the StopScreenshot/WinScreenshot EMA table:
    Counts how many valid EMAs among {M1, M5, M15, M30, H1, H4} x {EMA20, EMA50, EMA100, EMA200}
    are positioned AGAINST the trade relative to SignalBarClose (for BUY: EMA > SignalBarClose;
    for SELL: EMA < SignalBarClose). Returns (against_count, valid_count).
    """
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


def extract_pre_order1_features(
    f: Dict[str, str],
    t: Dict[str, str],
    g: Dict[str, Dict[str, str]],
) -> Dict[str, float]:
    """Canonical strictly pre-Order-1 (t < Step1OrderSend) scale-invariant feature dictionary."""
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
        "atr_distance_usd": atr_d,  # excluded from primary ScaleInv features; sensitivity only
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
    """Load all 42,318 GannSignal rows keyed as {SignalID: {Timeframe: row}}."""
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


def load_canonical_5742_setups(file2_root: Path = FILE2_ROOT_DEFAULT) -> List[Dict]:
    """
    Load ALL 5,742 executed setups (5,741 RX Labels closed + #5742 Broker Stop-Out -$242.57)
    with exact ground-truth outcomes, exact entry & close timestamps (for strict causal WF),
    and strictly pre-Order-1 scale-invariant features.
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
    tds_by_setup = {}
    for r in read_csv_skip_sep(
        run_dir / "FAM_MT5Research_TESTER_123456_XAUUSD_20140103_000000_T421755000_U889_A42298BB9_XAUUSD_PERIOD_M1_TradingDivergenceSignals.csv",
        ";",
    ):
        if r.get("WasExecuted") == "1" and r.get("SetupID", "").isdigit():
            tds_by_setup[int(r["SetupID"])] = r
    gann_by_sig = load_gann_by_signal(run_dir)

    pos_steps: Dict[int, List[Dict[str, str]]] = {}
    for r in read_csv_skip_sep(run_dir / "PositionOpenDataset_XAUUSD.csv", ","):
        sid = int(r["SetupID"])
        pos_steps.setdefault(sid, []).append(r)

    records: List[Dict] = []
    for sid in sorted(rx_feat.keys()):
        f = rx_feat[sid]
        s = rx_lbl.get(sid)
        t = tds_by_setup[sid]
        sig_id = t.get("SignalID", "")
        gmap = gann_by_sig.get(sig_id, {})

        entry_time_str = (s.get("Step1FillTime") if s else "") or f.get("EntryTime", "") or t.get("SignalTime", "")
        entry_dt = parse_mt5_dt(entry_time_str)
        year = entry_dt.year if entry_dt else int(entry_time_str[:4])

        if s is not None and s.get("FinalEvent") != "EOT_OPEN":
            close_time_str = s.get("CloseTime", "")
            close_dt = parse_mt5_dt(close_time_str)
            max_step = int(s["MaxStep"])
            close_reason = s.get("FinalEvent", "")
            net_pnl = float(s["FinalProfit"])
            is_stop = 1 if close_reason == "STOP" else 0
            hold_min = minutes_between(entry_time_str, close_time_str)
            mfe_money = float(s.get("MFEMoney", "0") or "0")
            mae_money = float(s.get("MAEMoney", "0") or "0")
            direction = (s.get("Direction") or t.get("Side") or "").upper()
        else:
            # #5742 Broker Stop-Out at 2025.12.22 09:05:32 (logged as EOT_OPEN in Labels; verified in 20261221.log: 4 legs, -$242.57)
            assert sid == 5742, f"Unexpected EOT_OPEN/missing RX_Labels row for SetupID={sid}"
            close_time_str = "2025.12.22 09:05:32"
            close_dt = parse_mt5_dt(close_time_str)
            max_step = max((int(p["StepNo"]) for p in pos_steps.get(sid, [])), default=4)
            close_reason = "BROKER_STOP_OUT"
            net_pnl = -242.57
            is_stop = 1
            hold_min = minutes_between(entry_time_str, close_time_str)
            mfe_money = 0.0
            mae_money = -242.57
            direction = t.get("Side", "SELL").upper()

        feats = extract_pre_order1_features(f, t, gmap)
        records.append({
            "setup_id": sid,
            "signal_id": sig_id,
            "direction": direction,
            "entry_time": entry_time_str,
            "entry_dt": entry_dt,
            "close_time": close_time_str,
            "close_dt": close_dt,
            "year": year,
            "close_year": close_dt.year if close_dt else year,
            "max_step": max_step,
            "close_reason": close_reason,
            "net_pnl": net_pnl,
            "hold_min": hold_min,
            "mfe_money": mfe_money,
            "mae_money": mae_money,
            "y_step4": 1 if max_step >= 4 else 0,
            "y_step5": 1 if max_step >= 5 else 0,
            "y_stop": is_stop,
            "atr_d": to_float(f.get("ATRDistance")),
            "entry_price": to_float(f.get("FillPrice") or t.get("SignalBarClose")),
            "signal_close": to_float(t.get("SignalBarClose")),
            "pattern_type": t.get("PatternType", ""),
            "pivot_scale": t.get("PivotScale", ""),
            "match_type": t.get("MatchType", ""),
            "features": feats,
            "ds02": f,
            "tds": t,
            "pos_steps": sorted(pos_steps.get(sid, []), key=lambda x: int(x["StepNo"])),
        })
    assert len(records) == 5742, f"Expected 5,742 setups, got {len(records)}"
    assert sum(r["y_stop"] for r in records) == 96, f"Expected 96 stops, got {sum(r['y_stop'] for r in records)}"
    assert sum(r["y_step4"] for r in records) == 664, f"Expected 664 step4+, got {sum(r['y_step4'] for r in records)}"
    assert sum(r["y_step5"] for r in records) == 261, f"Expected 261 step5, got {sum(r['y_step5'] for r in records)}"
    tot_pnl = round(sum(r["net_pnl"] for r in records), 2)
    assert tot_pnl == -9986.08, f"Expected -$9,986.08 total PnL, got {tot_pnl}"
    return records

