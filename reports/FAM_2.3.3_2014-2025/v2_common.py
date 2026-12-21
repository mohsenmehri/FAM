"""Shared utilities for FAM 2.3.3 Audit Workbook V2 reproduction pipeline.

Provides:
- Deterministic path resolution for an extracted MT5 archive root (`--extracted-dir`).
- Exact integer-cent and Decimal monetary arithmetic (zero IEEE-754 accumulation drift).
- Single-pass CSV & UTF-16LE MT5 journal readers.
- Exact descriptive statistics (mean, median, P10, Q25, Q75, P90) without external stats deps.
"""
from __future__ import annotations

import csv
import datetime as dt
import hashlib
import json
import math
from decimal import Decimal, ROUND_HALF_UP
from pathlib import Path
from typing import Any, Callable, Iterable, Iterator, Sequence

CONTRACT_OZ_PER_LOT = Decimal("100")
INITIAL_DEPOSIT_CENTS = 1_000_000  # $10,000.00
STEP_LOT_MAP: dict[int, Decimal] = {
    1: Decimal("0.01"),
    2: Decimal("0.02"),
    3: Decimal("0.03"),
    4: Decimal("0.04"),
    5: Decimal("0.05"),
}
GANN_TFS: tuple[str, ...] = ("M1", "M5", "M15", "M30", "H1", "H4")
ME_HORIZONS: tuple[str, ...] = ("5m", "10m", "15m", "30m", "60m", "120m", "180m", "240m")
PIVOT_SCALES: tuple[str, ...] = ("SUPER_MINOR", "MINOR", "MID_MAJOR", "MAJOR")


def resolve_archive_paths(extracted_dir: Path) -> tuple[Path, Path, Path, dict[str, Any]]:
    """Locate manifest, run directory, and MT5 UTF-16LE journal inside `extracted_dir`."""
    root = Path(extracted_dir).resolve()
    manifests = sorted(root.rglob("FAM_RunManifest*.json"))
    if not manifests:
        raise FileNotFoundError(f"No FAM_RunManifest*.json found under {root}")
    manifest_path = manifests[0]
    run_dir = manifest_path.parent
    manifest = json.loads(manifest_path.read_text(encoding="utf-8-sig"))

    log_candidates = sorted(root.rglob("20261221.log"))
    if not log_candidates:
        log_candidates = sorted(root.rglob("*.log"))
    if not log_candidates:
        raise FileNotFoundError(f"No MT5 tester .log file found under {root}")
    log_path = log_candidates[0]
    return root, run_dir, log_path, manifest


def iter_csv_dicts(path: Path, sep: str | None = None) -> Iterator[dict[str, str]]:
    """Stream CSV rows as dicts, automatically handling UTF-8 BOM and `sep=` directive."""
    with path.open("r", encoding="utf-8-sig", newline="") as fh:
        first = fh.readline()
        if first.startswith("sep="):
            detected_sep = first.strip().split("=", 1)[1]
        else:
            detected_sep = sep or (";" if first.count(";") > first.count(",") else ",")
            fh.seek(0)
        yield from csv.DictReader(fh, delimiter=sep or detected_sep)


def find_dataset_file(run_dir: Path, pattern: str) -> Path:
    matches = sorted(run_dir.glob(pattern))
    if not matches:
        raise FileNotFoundError(f"Dataset matching {pattern!r} not found in {run_dir}")
    return matches[0]


def to_cents(value: str | float | Decimal | None) -> int:
    """Parse a USD string/number into exact integer cents using ROUND_HALF_UP."""
    if value is None:
        return 0
    s = str(value).strip()
    if not s:
        return 0
    d = Decimal(s)
    return int((d * Decimal("100")).quantize(Decimal("1"), rounding=ROUND_HALF_UP))


def cents_to_float(cents: int) -> float:
    """Convert exact integer cents to a clean 2-decimal float."""
    return float(Decimal(cents) / Decimal("100"))


def cents_to_dec(cents: int) -> Decimal:
    return Decimal(cents) / Decimal("100")


def round_dec(val: float | Decimal, places: int = 4) -> float:
    q = Decimal("1").scaleb(-places)
    return float(Decimal(str(val)).quantize(q, rounding=ROUND_HALF_UP))


def safe_float(val: str | None) -> float | None:
    if val is None:
        return None
    s = val.strip()
    if not s:
        return None
    try:
        v = float(s)
        return None if (math.isnan(v) or math.isinf(v)) else v
    except ValueError:
        return None


def safe_int(val: str | None) -> int | None:
    if val is None:
        return None
    s = val.strip()
    if not s:
        return None
    try:
        return int(s)
    except ValueError:
        return None


def parse_mt5_dt(ts: str) -> dt.datetime | None:
    s = (ts or "").strip()
    if not s:
        return None
    for fmt in ("%Y.%m.%d %H:%M:%S", "%Y.%m.%d %H:%M"):
        try:
            return dt.datetime.strptime(s, fmt)
        except ValueError:
            continue
    return None


def calendar_nights(open_ts: str, close_ts: str) -> int:
    d1 = parse_mt5_dt(open_ts)
    d2 = parse_mt5_dt(close_ts)
    if d1 is None or d2 is None:
        return 0
    return (d2.date() - d1.date()).days


def duration_hours(open_ts: str, close_ts: str) -> float:
    d1 = parse_mt5_dt(open_ts)
    d2 = parse_mt5_dt(close_ts)
    if d1 is None or d2 is None:
        return 0.0
    return round((d2 - d1).total_seconds() / 3600.0, 4)


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        while True:
            chunk = fh.read(1024 * 1024)
            if not chunk:
                break
            h.update(chunk)
    return h.hexdigest()


def percentile_sorted(sorted_vals: Sequence[float], q: float) -> float | None:
    """Linear-interpolation percentile (`q` in [0.0, 1.0]) on an already-sorted sequence."""
    n = len(sorted_vals)
    if n == 0:
        return None
    if n == 1:
        return float(sorted_vals[0])
    pos = q * (n - 1)
    lo = int(math.floor(pos))
    hi = int(math.ceil(pos))
    if lo == hi:
        return float(sorted_vals[lo])
    frac = pos - lo
    return float(sorted_vals[lo] + frac * (sorted_vals[hi] - sorted_vals[lo]))


def describe_values(vals: Iterable[float], places: int = 4) -> dict[str, Any]:
    """Compute exact N, mean, P10, Q25, median (P50), Q75, P90 on numeric values."""
    arr = sorted(float(v) for v in vals if v is not None and not math.isnan(v) and not math.isinf(v))
    n = len(arr)
    if n == 0:
        return {"n": 0, "mean": None, "p10": None, "q25": None, "median": None, "q75": None, "p90": None}
    mean_v = sum(arr) / n
    return {
        "n": n,
        "mean": round(mean_v, places),
        "p10": round(percentile_sorted(arr, 0.10), places),
        "q25": round(percentile_sorted(arr, 0.25), places),
        "median": round(percentile_sorted(arr, 0.50), places),
        "q75": round(percentile_sorted(arr, 0.75), places),
        "p90": round(percentile_sorted(arr, 0.90), places),
    }


def compute_group_stats_cents(rows: Sequence[dict[str, Any]]) -> dict[str, Any]:
    """Exact integer-cent aggregation matching V1 summary schema + expectancy."""
    total = len(rows)
    closed = [r for r in rows if r["IsCensored"] == "0"]
    cents_list = [to_cents(r["FinalProfit"]) for r in closed]
    wins = sum(1 for c in cents_list if c > 0)
    losses = sum(1 for c in cents_list if c < 0)
    stops = sum(1 for r in rows if r["FinalEvent"] == "STOP")
    losing_tp = sum(1 for r in closed if r["FinalEvent"] == "TP" and to_cents(r["FinalProfit"]) < 0)
    pos_c = sum(c for c in cents_list if c > 0)
    neg_c = sum(c for c in cents_list if c < 0)
    net_c = pos_c + neg_c
    pf = round((-pos_c / neg_c), 3) if neg_c < 0 else None
    exp = round((net_c / 100.0) / len(closed), 4) if closed else None
    return {
        "setups": total,
        "closed": len(closed),
        "wins": wins,
        "losses": losses,
        "stops": stops,
        "losing_tp": losing_tp,
        "pos_cents": pos_c,
        "neg_cents": neg_c,
        "net_cents": net_c,
        "pos_usd": cents_to_float(pos_c),
        "neg_usd": cents_to_float(neg_c),
        "net_usd": cents_to_float(net_c),
        "pf": pf,
        "expectancy": exp,
    }


def parse_journal_single_pass(log_path: Path) -> dict[str, Any]:
    """Read the 733 MB UTF-16LE MT5 tester journal ONCE and extract all audit records."""
    screenshots: dict[str, dict[str, str]] = {}
    margin_rejections: list[dict[str, Any]] = []
    stop_out_events: list[dict[str, Any]] = []
    emergency_lines: list[dict[str, str]] = []
    setup_5715_timeline: list[dict[str, str]] = []
    setup_5742_deals: list[dict[str, Any]] = []
    final_balance_line: str = ""
    swap_mentions = 0
    commission_lines = 0

    pending_nem: dict[str, Any] | None = None

    with log_path.open("r", encoding="utf-16", errors="replace") as fh:
        for raw in fh:
            if "\t" not in raw:
                continue
            body = raw.rsplit("\t", 1)[-1].strip()
            if len(body) < 20:
                continue
            ts = body[:19]
            msg = body[22:].strip() if len(body) > 22 else ""

            if "swap" in msg.lower():
                swap_mentions += 1

            # 1. Screenshot saved lines
            if "_SCREENSHOT_SAVED|" in msg:
                kv = dict(tok.split("=", 1) for tok in msg.split("|") if "=" in tok)
                fname = kv.get("File", "").split("\\")[-1]
                if fname:
                    screenshots[fname] = kv

            # 2. Margin rejections + companion `current account state:` line
            if "not enough money for order" in msg:
                rec = {
                    "time": ts,
                    "event_type": "NOT_ENOUGH_MONEY",
                    "message": msg,
                    "side": "BUY" if " buy " in msg else ("SELL" if " sell " in msg else ""),
                    "balance": None,
                    "equity": None,
                    "margin": None,
                    "free_margin": None,
                    "commission": None,
                }
                # parse lot & price e.g. [#38715 buy limit 0.05 XAUUSD at 3399.31]
                if "[" in msg and "]" in msg:
                    inside = msg[msg.index("[") + 1 : msg.index("]")]
                    toks = inside.split()
                    for idx, tok in enumerate(toks):
                        if tok == "XAUUSD" and idx >= 1:
                            rec["lot"] = safe_float(toks[idx - 1])
                        if tok == "at" and idx + 1 < len(toks):
                            rec["price"] = safe_float(toks[idx + 1])
                margin_rejections.append(rec)
                pending_nem = rec
            elif pending_nem is not None and "current account state:" in msg:
                commission_lines += 1
                # Example: current account state: Balance: 345.00, Credit: 0.00, Commission: 0.00, ... Equity 97.86, Margin: 68.47, FreeMargin: 29.39
                clean = msg.split("current account state:", 1)[1]
                for part in clean.split(","):
                    p = part.strip()
                    if p.startswith("Balance:"):
                        pending_nem["balance"] = safe_float(p.split(":", 1)[1])
                    elif p.startswith("Commission:"):
                        pending_nem["commission"] = safe_float(p.split(":", 1)[1])
                    elif p.startswith("Equity"):
                        pending_nem["equity"] = safe_float(p.replace("Equity:", "").replace("Equity", "").strip())
                    elif p.startswith("Margin:"):
                        pending_nem["margin"] = safe_float(p.split(":", 1)[1])
                    elif p.startswith("FreeMargin:"):
                        pending_nem["free_margin"] = safe_float(p.split(":", 1)[1])
                pending_nem = None
            else:
                if "current account state:" in msg and "Commission:" in msg:
                    commission_lines += 1

            # 3. Broker stop-out & emergency end lines
            if "position stop out triggered" in msg:
                stop_out_events.append({"time": ts, "event_type": "BROKER_STOP_OUT", "message": msg})
            if ts == "2025.10.27 11:36:00" and any(
                k in msg for k in ("stop out triggered", "deal #", "stop-out", "EOT_CENSOR")
            ):
                emergency_lines.append({"time": ts, "message": msg})
            if "final balance" in msg.lower():
                final_balance_line = f"{ts} | {msg}"

            # 4. Exact Setup #5715 close-second timeline (2025.10.09 17:16:31)
            if ts == "2025.10.09 17:16:31" and any(
                k in msg
                for k in (
                    "#40235",
                    "#40236",
                    "ACCOUNT_STOP",
                    "STOP_SCREENSHOT_SAVED",
                    "DIVERGENCE_TXT_LEG_FILLED",
                    "RecordAnalysis ENTER",
                )
            ):
                setup_5715_timeline.append({"time": ts, "message": msg})

            # 5. Setup #5742 stop-out liquidation deals
            if ts == "2025.10.27 11:36:00" and "position stop out triggered" in msg:
                setup_5742_deals.append({"time": ts, "kind": "STOP_OUT", "message": msg})
            elif ts == "2025.10.27 11:36:00" and msg.startswith("deal #2328"):
                setup_5742_deals.append({"time": ts, "kind": "DEAL", "message": msg})

    return {
        "screenshots": screenshots,
        "margin_rejections": margin_rejections,
        "stop_out_events": stop_out_events,
        "emergency_lines": emergency_lines,
        "setup_5715_timeline": setup_5715_timeline,
        "setup_5742_deals": setup_5742_deals,
        "final_balance_line": final_balance_line,
        "swap_mentions_in_log": swap_mentions,
        "commission_account_state_lines": commission_lines,
    }
