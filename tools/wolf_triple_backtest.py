#!/usr/bin/env python3
"""Reproducible XAUUSD M1 audit for WOLF triple-divergence engines.

This is an independent reference implementation, not TradingView's broker
emulator.  It mirrors the detection rules in 2.txt, then applies an explicit,
conservative M1 execution model to the five-leg MT5 ladder, plus a validated
Pine-emulator mode for direct TradingView comparisons.

Raw market data is intentionally not stored in this repository.  Expected input
is the public Best6626840/xauusd-m1-data yearly gzip files described in the
audit report.
"""
from __future__ import annotations

import argparse
import json
import math
from dataclasses import dataclass, field
from pathlib import Path
from typing import Iterable

import numpy as np
import pandas as pd


TICK = 0.001
COMMISSION_RATE = 0.000008     # Pine commission_value=0.0008 means 0.0008 percent per side
SLIPPAGE = 0.020               # 20 points / $0.02, explicit stress assumption
STEP_ATR_MULT = 2.5
EXTRA_TICKS = 1


@dataclass(frozen=True)
class ExecutionConfig:
    """Execution assumptions shared by the simulator and diagnostics.

    ``conservative`` is the independent stress model used for the audit:
    bid OHLC, half-spread, adverse slippage, and adverse-first intrabar paths.
    ``pine`` mirrors the parts of TradingView's emulator that materially affect
    this strategy: no synthetic spread/slippage, 0.01 mintick, close-filled
    market entries, limit entries first live on the following bar, and exits
    eligible at the close of the bar on which they are submitted.
    """

    model: str = "conservative"
    tick: float = TICK
    commission_rate: float = COMMISSION_RATE
    slippage: float = SLIPPAGE
    use_spread: bool = True


@dataclass
class Market:
    frame: pd.DataFrame
    time: pd.DatetimeIndex
    o: np.ndarray
    h: np.ndarray
    l: np.ndarray
    c: np.ndarray
    spread: np.ndarray
    rsi: np.ndarray
    atr: np.ndarray

    def __len__(self) -> int:
        return len(self.c)


@dataclass
class Pivot:
    idx: int
    price: float
    rsi: float                  # confirmed same-bar RSI pivot, or NaN
    rsi_sample: float           # RSI on the price-pivot candle, for diagnostics
    kind: int                   # -1 low, +1 high
    atr: float


@dataclass
class QualityConfig:
    min_rsi_step: float = 0.0
    min_rsi_total: float = 0.0
    min_leg_atr: float = 0.0
    min_price_step_atr: float = 0.0
    min_third_leg_atr: float = 0.0
    min_correction_atr: float = 0.0
    min_correction_rsi: float = 0.0
    min_correction_bars: int = 1
    max_gap_ratio: float = math.inf
    require_slope_decay: bool = False


@dataclass
class Signal:
    bar: int                    # confirmation bar, not pivot bar
    direction: int              # +1 buy, -1 sell
    p1: int
    p2: int
    p3: int
    price1: float
    price2: float
    price3: float
    rsi1: float
    rsi2: float
    rsi3: float
    model: str
    metrics: dict[str, float] = field(default_factory=dict)

    @property
    def key(self) -> tuple[int, int]:
        return self.bar, self.direction


@dataclass
class Leg:
    qty: int
    raw_price: float
    price: float
    commission: float
    bar: int


@dataclass
class SetupTrade:
    direction: int
    signal_bar: int
    entry_bar: int
    exit_bar: int
    legs: list[Leg]
    exit_price: float
    exit_commission: float
    gross_pnl: float
    net_pnl: float
    forced_close: bool
    regime: str


def load_market(data_dir: Path, years: Iterable[int]) -> Market:
    frames = []
    for year in years:
        path = data_dir / f"XAUUSDm_M1_{year}.csv.gz"
        if not path.exists():
            raise FileNotFoundError(path)
        part = pd.read_csv(path, usecols=["time_utc", "open", "high", "low", "close", "spread_points"])
        frames.append(part)
    df = pd.concat(frames, ignore_index=True)
    df["time_utc"] = pd.to_datetime(df["time_utc"], utc=True)
    df = df.sort_values("time_utc").drop_duplicates("time_utc").reset_index(drop=True)
    values = df[["open", "high", "low", "close"]].to_numpy(dtype=float)
    if not np.isfinite(values).all():
        raise ValueError("Non-finite OHLC data")
    if ((df.high < df[["open", "close", "low"]].max(axis=1)) |
            (df.low > df[["open", "close", "high"]].min(axis=1)) |
            (df.high < df.low)).any():
        raise ValueError("Invalid OHLC ordering")
    spread = df["spread_points"].to_numpy(dtype=float) * 0.001
    spread = np.where(np.isfinite(spread) & (spread >= 0), spread, np.nanmedian(spread))
    o, h, l, c = values.T
    rsi = wilder_rsi(c, 14)
    atr = wilder_atr(h, l, c, 14)
    return Market(df, pd.DatetimeIndex(df.time_utc), o, h, l, c, spread, rsi, atr)


def wilder_rma(values: np.ndarray, length: int) -> np.ndarray:
    out = np.full(len(values), np.nan, dtype=float)
    valid = np.flatnonzero(~np.isnan(values))
    if len(valid) < length:
        return out
    start = int(valid[0])
    seed = values[start:start + length]
    if len(seed) < length or np.isnan(seed).any():
        return out
    out[start + length - 1] = float(np.mean(seed))
    alpha = 1.0 / length
    for i in range(start + length, len(values)):
        out[i] = out[i - 1] + alpha * (values[i] - out[i - 1])
    return out


def wilder_rsi(close: np.ndarray, length: int) -> np.ndarray:
    delta = np.diff(close, prepend=np.nan)
    up = np.where(delta > 0, delta, 0.0)
    down = np.where(delta < 0, -delta, 0.0)
    up[0] = np.nan
    down[0] = np.nan
    avg_up = wilder_rma(up, length)
    avg_down = wilder_rma(down, length)
    out = np.full(len(close), 50.0, dtype=float)
    valid = ~np.isnan(avg_up) & ~np.isnan(avg_down)
    zero = valid & (avg_up == 0) & (avg_down == 0)
    normal = valid & ~zero
    out[zero] = 50.0
    rs = avg_up[normal] / avg_down[normal]
    out[normal] = 100.0 - 100.0 / (1.0 + rs)
    out[avg_down == 0] = 100.0
    out[(avg_down == 0) & (avg_up == 0)] = 50.0
    out[:length] = np.nan
    return out


def wilder_atr(high: np.ndarray, low: np.ndarray, close: np.ndarray, length: int) -> np.ndarray:
    tr = np.empty(len(close), dtype=float)
    tr[0] = high[0] - low[0]
    tr[1:] = np.maximum.reduce([
        high[1:] - low[1:],
        np.abs(high[1:] - close[:-1]),
        np.abs(low[1:] - close[:-1]),
    ])
    return wilder_rma(tr, length)


def pivot_map(values: np.ndarray, left: int, right: int, kind: int) -> dict[int, float]:
    """Return pivot-bar -> value using Pine's asymmetric tie rule.

    Pine accepts equality on the left side but requires a strict extreme on the
    right: high >= left highs and high > right highs; low <= left lows and
    low < right lows.  Confirmation time is handled by the caller.
    """
    s = pd.Series(values)
    left_values = [s.shift(i) for i in range(1, left + 1)]
    right_values = [s.shift(-i) for i in range(1, right + 1)]
    left_extreme = pd.concat(left_values, axis=1).max(axis=1) if kind > 0 else pd.concat(left_values, axis=1).min(axis=1)
    right_extreme = pd.concat(right_values, axis=1).max(axis=1) if kind > 0 else pd.concat(right_values, axis=1).min(axis=1)
    mask = (s >= left_extreme) & (s > right_extreme) if kind > 0 else (s <= left_extreme) & (s < right_extreme)
    indices = np.flatnonzero(mask.fillna(False).to_numpy())
    indices = indices[(indices >= left) & (indices < len(values) - right)]
    return {int(i): float(values[i]) for i in indices}


def line_clear(m: Market, x1: int, y1: float, x2: int, y2: float,
               bullish: bool, oscillator: bool, tolerance: float = 0.0) -> bool:
    if x2 - x1 <= 1:
        return True
    actual = m.rsi[x1 + 1:x2] if oscillator else (m.l[x1 + 1:x2] if bullish else m.h[x1 + 1:x2])
    offsets = np.arange(1, x2 - x1, dtype=float)
    on_line = y1 + (y2 - y1) * offsets / float(x2 - x1)
    if oscillator:
        return bool(np.all(np.isfinite(actual)) and np.all(
            actual >= on_line - tolerance if bullish else actual <= on_line + tolerance))
    return bool(np.all(np.isfinite(actual)) and np.all(
        actual >= on_line - tolerance if bullish else actual <= on_line + tolerance))


def emitted_signals(signals: list[Signal]) -> list[Signal]:
    """Match oneDirection at 2.txt:673-675."""
    grouped: dict[int, list[Signal]] = {}
    for sig in signals:
        grouped.setdefault(sig.bar, []).append(sig)
    out = []
    for bar in sorted(grouped):
        directions = {s.direction for s in grouped[bar]}
        if len(directions) == 1:
            out.append(grouped[bar][0])
    return out


def detect_legacy(m: Market, left: int = 3, right: int = 1) -> list[Signal]:
    """Faithful default-path reference for 2.txt (minor pivots only)."""
    pl = pivot_map(m.l, left, right, -1)
    ph = pivot_map(m.h, left, right, +1)
    rl = pivot_map(m.rsi, left, right, -1)
    rh = pivot_map(m.rsi, left, right, +1)
    signals: list[Signal] = []

    for bullish, price_pivots, rsi_pivots in ((True, pl, rl), (False, ph, rh)):
        r_indices: list[int] = []
        r_values: list[float] = []
        pi: list[int] = []
        pv: list[float] = []
        ri: list[int] = []
        rv: list[float] = []
        active_end = -1

        for bar in range(len(m)):
            idx = bar - right
            if idx in rsi_pivots:
                if not r_indices or r_indices[-1] != idx:
                    r_indices.append(idx)
                    r_values.append(rsi_pivots[idx])
                    if len(r_indices) > 100:
                        r_indices.pop(0)
                        r_values.pop(0)
            if idx not in price_pivots:
                continue
            best_i = None
            best_dist = 4
            for j, r_idx in enumerate(r_indices):
                distance = abs(r_idx - idx)
                if r_idx <= idx and distance < best_dist:
                    best_dist = distance
                    best_i = j
            if best_i is None:
                continue
            r_idx = r_indices[best_i]
            if ri and r_idx <= ri[-1]:
                continue
            pi.append(idx)
            pv.append(price_pivots[idx])
            ri.append(r_idx)
            rv.append(r_values[best_i])
            if len(pi) > 40:
                pi.pop(0); pv.pop(0); ri.pop(0); rv.pop(0)
            n = len(pi)
            if n < 3:
                continue
            k = n - 1
            p3, c, z = pi[k], pv[k], rv[k]
            best: tuple[int, int] | None = None
            best_span = -1
            for i in range(0, n - 2):
                p1, a, x = pi[i], pv[i], rv[i]
                if p3 - p1 <= best_span or p1 <= active_end or p3 - p1 > 90:
                    continue
                for j in range(i + 1, n - 1):
                    p2, b, y = pi[j], pv[j], rv[j]
                    gaps = 8 <= p2 - p1 <= 150 and 8 <= p3 - p2 <= 150
                    price_shape = (b <= a and c <= b and c < a) if bullish else (b >= a and c >= b and c > a)
                    rsi_shape = (y >= x and z >= y and z > x) if bullish else (y <= x and z <= y and z < x)
                    if not (gaps and price_shape and rsi_shape and p3 - p1 > best_span):
                        continue
                    r1, r2 = ri[i], ri[j]
                    visible = (
                        line_clear(m, p1, a, p2, b, bullish, False) and
                        line_clear(m, p2, b, p3, c, bullish, False) and
                        line_clear(m, r1, x, r2, y, bullish, True) and
                        line_clear(m, r2, y, ri[k], z, bullish, True)
                    )
                    if visible:
                        best = (i, j)
                        best_span = p3 - p1
            if best is not None:
                i, j = best
                signals.append(Signal(
                    bar=bar, direction=1 if bullish else -1,
                    p1=pi[i], p2=pi[j], p3=pi[k],
                    price1=pv[i], price2=pv[j], price3=pv[k],
                    rsi1=rv[i], rsi2=rv[j], rsi3=rv[k], model="legacy",
                ))
                active_end = p3
    return emitted_signals(signals)


def leg_stats(m: Market, start: Pivot, end: Pivot, bullish: bool) -> dict[str, float]:
    """Stats for a price push in the pattern direction (down for bullish)."""
    if not (np.isfinite(start.rsi_sample) and np.isfinite(end.rsi_sample) and
            np.isfinite(start.atr) and np.isfinite(end.atr)):
        return {}
    sign = 1.0 if bullish else -1.0
    price_move = sign * (start.price - end.price)
    rsi_move = sign * (start.rsi_sample - end.rsi_sample)
    bars = max(1, end.idx - start.idx)
    atr_ref = max(start.atr, end.atr, 1e-12)
    return {
        "price_move": price_move,
        "price_atr": price_move / atr_ref,
        "rsi_move": rsi_move,
        "rsi_slope": rsi_move / bars,
        "bars": float(bars),
        "normalized_strength": price_move / (atr_ref * math.sqrt(bars)),
    }


def pattern_metrics(m: Market, pivots: list[Pivot], k: int, bullish: bool) -> dict[str, float]:
    p1, h12, p2, h23, p3 = (pivots[k - 4], pivots[k - 3], pivots[k - 2], pivots[k - 1], pivots[k])
    h0 = pivots[k - 5]
    legs = [leg_stats(m, h0, p1, bullish), leg_stats(m, h12, p2, bullish), leg_stats(m, h23, p3, bullish)]
    corrections = [leg_stats(m, p1, h12, not bullish), leg_stats(m, p2, h23, not bullish)]
    if not all(legs) or not all(corrections):
        return {}
    out: dict[str, float] = {}
    for i, leg in enumerate(legs, 1):
        for name, value in leg.items():
            out[f"leg{i}_{name}"] = value
    for i, corr in enumerate(corrections, 1):
        for name, value in corr.items():
            out[f"corr{i}_{name}"] = value
    sign = 1.0 if bullish else -1.0
    out["price_step1_atr"] = sign * (p1.price - p2.price) / max(p1.atr, p2.atr, 1e-12)
    out["price_step2_atr"] = sign * (p2.price - p3.price) / max(p2.atr, p3.atr, 1e-12)
    out["rsi_step1"] = sign * (p2.rsi - p1.rsi)
    out["rsi_step2"] = sign * (p3.rsi - p2.rsi)
    out["rsi_total"] = sign * (p3.rsi - p1.rsi)
    gap1, gap2 = p2.idx - p1.idx, p3.idx - p2.idx
    out["gap1"] = float(gap1)
    out["gap2"] = float(gap2)
    out["gap_ratio"] = max(gap1, gap2) / max(1, min(gap1, gap2))
    out["atr"] = float(m.atr[p3.idx])
    out["atr_bps"] = float(m.atr[p3.idx] / m.c[p3.idx] * 10000.0)
    return out


def quality_ok(metrics: dict[str, float], q: QualityConfig) -> bool:
    if not metrics:
        return False
    required = [
        "rsi_step1", "rsi_step2", "rsi_total", "leg1_price_atr", "leg2_price_atr",
        "leg3_price_atr", "corr1_price_atr", "corr2_price_atr", "corr1_rsi_move",
        "corr2_rsi_move", "corr1_bars", "corr2_bars", "gap_ratio",
    ]
    if any(name not in metrics for name in required):
        return False
    if metrics["rsi_step1"] < q.min_rsi_step or metrics["rsi_step2"] < q.min_rsi_step:
        return False
    if metrics["rsi_total"] < q.min_rsi_total:
        return False
    if min(metrics[f"leg{i}_price_atr"] for i in (1, 2, 3)) < q.min_leg_atr:
        return False
    if metrics["leg3_price_atr"] < q.min_third_leg_atr:
        return False
    if q.min_price_step_atr > 0 and min(metrics[f"leg{i}_price_atr"] for i in (1, 2, 3)) < q.min_price_step_atr:
        return False
    if min(metrics["corr1_price_atr"], metrics["corr2_price_atr"]) < q.min_correction_atr:
        return False
    if min(metrics["corr1_rsi_move"], metrics["corr2_rsi_move"]) < q.min_correction_rsi:
        return False
    if min(metrics["corr1_bars"], metrics["corr2_bars"]) < q.min_correction_bars:
        return False
    if metrics["gap_ratio"] > q.max_gap_ratio:
        return False
    if q.require_slope_decay:
        s1, s2, s3 = (metrics[f"leg{i}_rsi_slope"] for i in (1, 2, 3))
        if not (s1 > 0 and s2 > 0 and s3 > 0 and s3 <= s2 * 1.05 and s2 <= s1 * 1.05):
            return False
    return True


def detect_structured(m: Market, quality: QualityConfig | None = None,
                      model: str = "exact", left: int = 3, right: int = 1,
                      rsi_left: int | None = None, check_lines: bool = True) -> list[Signal]:
    """Strict same-bar price/RSI co-pivots and consecutive alternating swings."""
    rsi_left = left if rsi_left is None else rsi_left
    pl = pivot_map(m.l, left, right, -1)
    ph = pivot_map(m.h, left, right, +1)
    rl = pivot_map(m.rsi, rsi_left, right, -1)
    rh = pivot_map(m.rsi, rsi_left, right, +1)
    pivots: list[Pivot] = []
    last_kind = 0
    active_end = {1: -1, -1: -1}
    signals: list[Signal] = []

    for bar in range(len(m)):
        idx = bar - right
        has_low, has_high = idx in pl, idx in ph
        if not (has_low or has_high):
            continue
        if has_low and has_high:
            kind = -1 if last_kind >= 0 else 1
        else:
            kind = -1 if has_low else 1
        if kind == last_kind:
            continue
        last_kind = kind
        rsi = (rl if kind < 0 else rh).get(idx, np.nan)
        atr = float(m.atr[idx]) if idx >= 0 else np.nan
        rsi_sample = float(m.rsi[idx]) if idx >= 0 else np.nan
        pivots.append(Pivot(idx, (pl if kind < 0 else ph)[idx], float(rsi), rsi_sample, kind, atr))
        if len(pivots) > 40:
            pivots.pop(0)
        n = len(pivots)
        if n < 6:
            continue
        k = n - 1
        newest = pivots[k]
        direction = 1 if newest.kind < 0 else -1
        if not np.isfinite(newest.rsi):
            continue
        p1, p2, p3 = pivots[k - 4], pivots[k - 2], pivots[k]
        if not all(np.isfinite(p.rsi) for p in (p1, p2, p3)):
            continue
        if p1.idx <= active_end[direction]:
            continue
        gap1, gap2 = p2.idx - p1.idx, p3.idx - p2.idx
        if not (8 <= gap1 <= 150 and 8 <= gap2 <= 150 and p3.idx - p1.idx <= 90):
            continue
        if direction == 1:
            shape = p2.price <= p1.price and p3.price <= p2.price and p3.price < p1.price
        else:
            shape = p2.price >= p1.price and p3.price >= p2.price and p3.price > p1.price
        rsi_shape = (p2.rsi >= p1.rsi and p3.rsi >= p2.rsi and p3.rsi > p1.rsi) if direction == 1 else (
            p2.rsi <= p1.rsi and p3.rsi <= p2.rsi and p3.rsi < p1.rsi)
        if not (shape and rsi_shape):
            continue
        visible = not check_lines or (
            line_clear(m, p1.idx, p1.price, p2.idx, p2.price, direction == 1, False) and
            line_clear(m, p2.idx, p2.price, p3.idx, p3.price, direction == 1, False) and
            line_clear(m, p1.idx, p1.rsi, p2.idx, p2.rsi, direction == 1, True) and
            line_clear(m, p2.idx, p2.rsi, p3.idx, p3.rsi, direction == 1, True)
        )
        if not visible:
            continue
        metrics = pattern_metrics(m, pivots, k, direction == 1)
        if quality is not None and not quality_ok(metrics, quality):
            continue
        signals.append(Signal(
            bar=bar, direction=direction, p1=p1.idx, p2=p2.idx, p3=p3.idx,
            price1=p1.price, price2=p2.price, price3=p3.price,
            rsi1=p1.rsi, rsi2=p2.rsi, rsi3=p3.rsi, model=model, metrics=metrics,
        ))
        active_end[direction] = p3.idx
    return emitted_signals(signals)


def round_tick(value: float, tick: float = TICK) -> float:
    """Round to a price increment using Pine's positive-price half-up rule."""
    if not np.isfinite(value) or tick <= 0:
        return value
    units = value / tick
    rounded = math.floor(units + 0.5) if units >= 0 else math.ceil(units - 0.5)
    places = min(12, max(0, math.ceil(-math.log10(tick) - 1e-9)))
    return round(rounded * tick, places)


def execute(raw_price: float, spread: float, direction: int, entering: bool,
            execution: ExecutionConfig = ExecutionConfig()) -> float:
    """Apply the selected fill-cost model to a raw OHLC price."""
    if execution.model == "pine":
        # OpenPineScript/TradingView report emulator fills on the symbol mintick.
        return round_tick(raw_price, execution.tick)
    spread_cost = spread / 2 if execution.use_spread else 0.0
    slip = execution.slippage
    # Long buys ask / sells bid; short sells bid / buys ask. Slippage is adverse.
    if direction == 1:
        return raw_price + (spread_cost if entering else -spread_cost) + (slip if entering else -slip)
    return raw_price - (spread_cost if entering else -spread_cost) - (slip if entering else -slip)


def commission_for(price: float, qty: int, execution: ExecutionConfig) -> float:
    value = abs(price * qty) * execution.commission_rate
    # TradingView's percent-commission emulator rounds each fill to 8 decimals.
    return round(value, 8) if execution.model == "pine" else value


def planned_target(count: int, bullish: bool, l1: float, d: float,
                   b2: float, b3: float, b4: float, b5: float,
                   execution: ExecutionConfig = ExecutionConfig()) -> float:
    sign = 1.0 if bullish else -1.0
    if count <= 1:
        target = l1 + sign * d
    elif count == 2:
        target = b2 + sign * d / 2
    elif count == 3:
        target = b3 + sign * d / 2
    elif count == 4:
        target = b4
    else:
        target = b5
    return round_tick(target, execution.tick)


def estimated_be(bullish: bool, legs: list[Leg],
                 execution: ExecutionConfig = ExecutionConfig()) -> float:
    qty = sum(leg.qty for leg in legs)
    if qty <= 0:
        return math.nan
    avg = sum(leg.qty * leg.price for leg in legs) / qty
    entry_fee = sum(leg.commission for leg in legs)
    fee_per_price = entry_fee / qty
    rate = execution.commission_rate
    raw = (avg + fee_per_price) / (1.0 - rate) if bullish else (avg - fee_per_price) / (1.0 + rate)
    buffered = raw + (EXTRA_TICKS * execution.tick if bullish else -EXTRA_TICKS * execution.tick)
    ticks = buffered / execution.tick
    return round_tick((math.ceil(ticks) if bullish else math.floor(ticks)) * execution.tick,
                      execution.tick)


def current_target(bullish: bool, legs: list[Leg], l1: float, d: float,
                   b2: float, b3: float, b4: float, b5: float,
                   execution: ExecutionConfig = ExecutionConfig()) -> float:
    count = len(legs)
    planned = planned_target(count, bullish, l1, d, b2, b3, b4, b5, execution)
    be = estimated_be(bullish, legs, execution)
    if count >= 4:
        return be
    return max(planned, be) if bullish else min(planned, be)


def simulate(m: Market, signals: list[Signal], regime_map: dict[int, str] | None = None,
             execution: ExecutionConfig = ExecutionConfig()) -> list[SetupTrade]:
    """Simulate the five-leg ladder under the selected execution model.

    Conservative mode uses long open->low->high and short open->high->low,
    fills pending adverse entries before the common target, fills gap-through
    targets at the open, and applies spread/slippage plus two-way commission.
    """
    if execution.model == "pine":
        return simulate_pine(m, signals, regime_map, execution)
    if execution.model != "conservative":
        raise ValueError(f"Unknown execution model: {execution.model}")
    by_bar: dict[int, Signal] = {s.bar: s for s in signals}
    trades: list[SetupTrade] = []
    active: dict | None = None

    def close_active(bar: int, raw_price: float, forced: bool = False) -> None:
        nonlocal active
        if active is None:
            return
        bullish = active["bullish"]
        legs: list[Leg] = active["legs"]
        spread = float(m.spread[bar])
        px = execute(raw_price, spread, 1 if bullish else -1, False, execution)
        exit_fee = sum(commission_for(px, leg.qty, execution) for leg in legs)
        gross = sum(leg.qty * (px - leg.price) * (1 if bullish else -1) for leg in legs)
        entry_fee = sum(leg.commission for leg in legs)
        trades.append(SetupTrade(
            direction=1 if bullish else -1,
            signal_bar=active["signal_bar"], entry_bar=active["entry_bar"], exit_bar=bar,
            legs=list(legs), exit_price=px, exit_commission=exit_fee,
            gross_pnl=gross, net_pnl=gross - entry_fee - exit_fee,
            forced_close=forced, regime=active["regime"],
        ))
        active = None

    for bar in range(len(m)):
        if active is not None:
            bullish = active["bullish"]
            direction = 1 if bullish else -1
            legs: list[Leg] = active["legs"]
            target = active["target"]
            spread = float(m.spread[bar])
            # Gap through the exit first.
            if bullish and m.o[bar] >= target:
                close_active(bar, m.o[bar])
            elif (not bullish) and m.o[bar] <= target:
                close_active(bar, m.o[bar])
            else:
                # Adverse path: fill pending entries before testing the target.
                for leg_index in range(len(legs), 5):
                    level = active["levels"][leg_index]
                    hit = m.l[bar] <= level if bullish else m.h[bar] >= level
                    if not hit:
                        continue
                    raw = min(m.o[bar], level) if bullish else max(m.o[bar], level)
                    px = execute(raw, spread, direction, True, execution)
                    qty = leg_index + 1
                    legs.append(Leg(qty, raw, px, commission_for(px, qty, execution), bar))
                    active["target"] = current_target(bullish, legs, active["l1"], active["d"],
                                                       active["b2"], active["b3"], active["b4"], active["b5"],
                                                       execution)
                target = active["target"]
                hit_target = m.h[bar] >= target if bullish else m.l[bar] <= target
                if hit_target:
                    close_active(bar, target)

        sig = by_bar.get(bar)
        if sig is None or active is not None:
            continue
        if not np.isfinite(m.atr[bar]) or m.atr[bar] <= 0:
            continue
        bullish = sig.direction == 1
        direction = sig.direction
        spread = float(m.spread[bar])
        px = execute(float(m.c[bar]), spread, direction, True, execution)
        first = Leg(1, float(m.c[bar]), px, commission_for(px, 1, execution), bar)
        d = max(float(m.atr[bar]) * STEP_ATR_MULT, execution.tick)
        sign = -1.0 if bullish else 1.0
        l1 = px
        l2 = l1 + sign * d
        l3 = l2 + sign * 2 * d
        l4 = l3 + sign * 3 * d
        l5 = l4 + sign * 5 * d
        levels = [round_tick(v, execution.tick) for v in (l1, l2, l3, l4, l5)]
        b2 = round_tick((l1 + 2 * l2) / 3, execution.tick)
        b3 = round_tick((l1 + 2 * l2 + 3 * l3) / 6, execution.tick)
        b4 = round_tick((l1 + 2 * l2 + 3 * l3 + 4 * l4) / 10, execution.tick)
        b5 = round_tick((l1 + 2 * l2 + 3 * l3 + 4 * l4 + 5 * l5) / 15, execution.tick)
        legs = [first]
        active = {
            "bullish": bullish, "signal_bar": sig.bar, "entry_bar": bar,
            "legs": legs, "levels": levels, "l1": round_tick(l1, execution.tick),
            "d": abs(levels[1] - levels[0]),
            "b2": b2, "b3": b3, "b4": b4, "b5": b5,
            "target": current_target(bullish, legs, round_tick(l1, execution.tick),
                                     abs(levels[1] - levels[0]), b2, b3, b4, b5, execution),
            "regime": (regime_map or {}).get(sig.bar, "all"),
        }
    if active is not None:
        close_active(len(m) - 1, float(m.c[-1]), forced=True)
    return trades


def simulate_pine(m: Market, signals: list[Signal], regime_map: dict[int, str] | None,
                  execution: ExecutionConfig) -> list[SetupTrade]:
    """Mirror the order timing and intrabar path used by the Pine v6 emulator.

    The original strategy submits its first market order on the signal close.
    With ``calc_on_order_fills=true`` that fill does not rerun the script until
    the next bar, so stages 2-5 are placed on the following close and are first
    live on the bar after that. The first exit is eligible at that following
    close under ``process_orders_on_close``. These details explain apparently
    paradoxical fills in the 2023 Pine comparison window.
    """
    by_bar: dict[int, Signal] = {s.bar: s for s in signals}
    trades: list[SetupTrade] = []
    active: dict | None = None

    def close_active(bar: int, raw_price: float, forced: bool = False) -> None:
        nonlocal active
        if active is None:
            return
        bullish = active["bullish"]
        legs: list[Leg] = active["legs"]
        px = execute(raw_price, float(m.spread[bar]), 1 if bullish else -1, False, execution)
        exit_fee = sum(commission_for(px, leg.qty, execution) for leg in legs)
        gross = sum(leg.qty * (px - leg.price) * (1 if bullish else -1) for leg in legs)
        entry_fee = sum(leg.commission for leg in legs)
        trades.append(SetupTrade(
            direction=1 if bullish else -1,
            signal_bar=active["signal_bar"], entry_bar=active["entry_bar"], exit_bar=bar,
            legs=list(legs), exit_price=px, exit_commission=exit_fee,
            gross_pnl=gross, net_pnl=gross - entry_fee - exit_fee,
            forced_close=forced, regime=active["regime"],
        ))
        active = None

    def fill_entry(active_state: dict, bar: int, leg_index: int, raw_price: float) -> None:
        bullish = active_state["bullish"]
        px = execute(raw_price, float(m.spread[bar]), 1 if bullish else -1, True, execution)
        qty = leg_index + 1
        active_state["legs"].append(Leg(qty, raw_price, px, commission_for(px, qty, execution), bar))
        active_state["target"] = current_target(
            bullish, active_state["legs"], active_state["l1"], active_state["d"],
            active_state["b2"], active_state["b3"], active_state["b4"], active_state["b5"],
            execution,
        )

    def process_at_price(active_state: dict, bar: int, price: float) -> None:
        """Fill orders already marketable at ``price``, entries before exits."""
        bullish = active_state["bullish"]
        # A gap can make several staged limits marketable at once. Pine visits
        # them in submission order (L2/S2, L3/S3, ...).
        for leg_index in range(len(active_state["legs"]), 5):
            level = active_state["levels"][leg_index]
            if (bullish and price <= level) or ((not bullish) and price >= level):
                fill_entry(active_state, bar, leg_index, price)
        target = active_state["target"]
        if (bullish and price >= target) or ((not bullish) and price <= target):
            close_active(bar, price)

    def process_bar(active_state: dict, bar: int) -> None:
        bullish = active_state["bullish"]
        o, h, l, c = float(m.o[bar]), float(m.h[bar]), float(m.l[bar]), float(m.c[bar])
        # This is the path OpenPineScript/TradingView use for ambiguous M1 bars:
        # visit the closer extreme first, then the other extreme, then close.
        whole = [o, h, l, c] if abs(h - o) <= abs(o - l) else [o, l, h, c]
        process_at_price(active_state, bar, o)
        if active is None:
            return
        for a, b in zip(whole, whole[1:]):
            if active is None or a == b:
                continue
            while active is not None:
                candidates: list[tuple[float, int, int, float]] = []
                for leg_index in range(len(active["legs"]), 5):
                    level = active["levels"][leg_index]
                    if bullish:
                        hit = b < a and a >= level >= b
                    else:
                        hit = b > a and a <= level <= b
                    if hit:
                        candidates.append((abs(level - a), 0, leg_index, level))
                target = active["target"]
                if bullish:
                    hit = b > a and a <= target <= b
                else:
                    hit = b < a and a >= target >= b
                if hit:
                    candidates.append((abs(target - a), 1, -1, target))
                if not candidates:
                    break
                _, kind, leg_index, event_price = min(candidates)
                process_at_price(active, bar, event_price)
                # process_at_price consumes every order marketable at this
                # price; continue looking farther along the same segment.
            if active is None:
                return

    for bar in range(len(m)):
        if active is not None:
            age = bar - active["signal_bar"]
            if age == 1:
                # No staged entry or exit order was live intrabar. An exit
                # submitted on this close can still fill at the close if the
                # close is already through its limit.
                target = active["target"]
                if ((active["bullish"] and m.c[bar] >= target) or
                        ((not active["bullish"]) and m.c[bar] <= target)):
                    close_active(bar, float(m.c[bar]))
            elif age >= 2:
                process_bar(active, bar)

        sig = by_bar.get(bar)
        if sig is None or active is not None:
            continue
        if not np.isfinite(m.atr[bar]) or m.atr[bar] <= 0:
            continue
        bullish = sig.direction == 1
        px = execute(float(m.c[bar]), float(m.spread[bar]), sig.direction, True, execution)
        first = Leg(1, float(m.c[bar]), px, commission_for(px, 1, execution), bar)
        d = max(float(m.atr[bar]) * STEP_ATR_MULT, execution.tick)
        sign = -1.0 if bullish else 1.0
        l1 = px
        l2 = l1 + sign * d
        l3 = l2 + sign * 2 * d
        l4 = l3 + sign * 3 * d
        l5 = l4 + sign * 5 * d
        levels = [round_tick(v, execution.tick) for v in (l1, l2, l3, l4, l5)]
        b2 = round_tick((l1 + 2 * l2) / 3, execution.tick)
        b3 = round_tick((l1 + 2 * l2 + 3 * l3) / 6, execution.tick)
        b4 = round_tick((l1 + 2 * l2 + 3 * l3 + 4 * l4) / 10, execution.tick)
        b5 = round_tick((l1 + 2 * l2 + 3 * l3 + 4 * l4 + 5 * l5) / 15, execution.tick)
        legs = [first]
        active = {
            "bullish": bullish, "signal_bar": sig.bar, "entry_bar": bar,
            "legs": legs, "levels": levels, "l1": round_tick(l1, execution.tick),
            "d": abs(levels[1] - levels[0]), "b2": b2, "b3": b3, "b4": b4, "b5": b5,
            "target": current_target(bullish, legs, round_tick(l1, execution.tick),
                                     abs(levels[1] - levels[0]), b2, b3, b4, b5, execution),
            "regime": (regime_map or {}).get(sig.bar, "all"),
        }
    if active is not None:
        close_active(len(m) - 1, float(m.c[-1]), forced=True)
    return trades


def explode_legs(trades: list[SetupTrade], execution: ExecutionConfig) -> list[SetupTrade]:
    """Return Pine-style closed trades: one record per filled entry ID."""
    out: list[SetupTrade] = []
    for trade in trades:
        for leg in trade.legs:
            exit_fee = commission_for(trade.exit_price, leg.qty, execution)
            gross = leg.qty * (trade.exit_price - leg.price) * trade.direction
            out.append(SetupTrade(
                direction=trade.direction,
                signal_bar=trade.signal_bar, entry_bar=leg.bar, exit_bar=trade.exit_bar,
                legs=[leg], exit_price=trade.exit_price, exit_commission=exit_fee,
                gross_pnl=gross, net_pnl=gross - leg.commission - exit_fee,
                forced_close=trade.forced_close, regime=trade.regime,
            ))
    return out


def metrics(trades: list[SetupTrade]) -> dict:
    if not trades:
        return {
            "trades": 0, "wins": 0, "losses": 0, "win_rate": 0.0,
            "avg_win": 0.0, "avg_loss": 0.0, "avg_win_loss_ratio": None,
            "profit_factor": 0.0, "net_pnl": 0.0, "max_drawdown": 0.0,
            "max_drawdown_pct": 0.0, "expectancy": 0.0, "forced_closes": 0,
        }
    pnl = np.array([t.net_pnl for t in trades], dtype=float)
    wins, losses = pnl[pnl > 0], pnl[pnl <= 0]
    gross_profit = float(wins.sum())
    gross_loss = float(-losses.sum())
    equity = np.cumsum(pnl)
    peaks = np.maximum.accumulate(np.concatenate(([0.0], equity)))[1:]
    drawdown = equity - peaks
    max_dd = float(-drawdown.min())
    avg_win = float(wins.mean()) if len(wins) else 0.0
    avg_loss = float(-losses.mean()) if len(losses) else 0.0
    return {
        "trades": len(trades), "wins": len(wins), "losses": len(losses),
        "win_rate": float(len(wins) / len(trades)),
        "avg_win": avg_win, "avg_loss": avg_loss,
        "avg_win_loss_ratio": avg_win / avg_loss if avg_loss else None,
        "profit_factor": gross_profit / gross_loss if gross_loss else (None if gross_profit else 0.0),
        "gross_profit": gross_profit, "gross_loss": gross_loss,
        "net_pnl": float(pnl.sum()), "max_drawdown": max_dd,
        "max_drawdown_pct": max_dd / 1000.0,
        "expectancy": float(pnl.mean()),
        "forced_closes": sum(t.forced_close for t in trades),
    }


def compare_signals(base: list[Signal], other: list[Signal]) -> dict:
    b, o = {s.key for s in base}, {s.key for s in other}
    return {"common": len(b & o), "removed": len(b - o), "new": len(o - b)}


def signal_frame(m: Market, signals: list[Signal]) -> pd.DataFrame:
    rows = []
    for s in signals:
        row = {
            "time_utc": pd.Timestamp(m.time[s.bar]), "confirmation_bar": s.bar,
            "direction": "BUY" if s.direction == 1 else "SELL", "model": s.model,
            "p1_bar": s.p1, "p2_bar": s.p2, "p3_bar": s.p3,
            "confirmation_lag_bars": s.bar - s.p3,
            "price1": s.price1, "price2": s.price2, "price3": s.price3,
            "rsi1": s.rsi1, "rsi2": s.rsi2, "rsi3": s.rsi3,
            "atr": float(m.atr[s.bar]), "atr_bps": float(m.atr[s.bar] / m.c[s.bar] * 10000),
        }
        row.update(s.metrics)
        rows.append(row)
    return pd.DataFrame(rows)


def trade_frame(m: Market, trades: list[SetupTrade]) -> pd.DataFrame:
    rows = []
    for t in trades:
        rows.append({
            "signal_time_utc": pd.Timestamp(m.time[t.signal_bar]),
            "entry_time_utc": pd.Timestamp(m.time[t.entry_bar]),
            "exit_time_utc": pd.Timestamp(m.time[t.exit_bar]),
            "direction": "LONG" if t.direction == 1 else "SHORT",
            "legs_filled": len(t.legs), "entry_avg": sum(x.qty * x.price for x in t.legs) / sum(x.qty for x in t.legs),
            "exit_price": t.exit_price, "gross_pnl": t.gross_pnl,
            "entry_commission": sum(x.commission for x in t.legs),
            "exit_commission": t.exit_commission, "net_pnl": t.net_pnl,
            "forced_close": t.forced_close, "regime": t.regime,
        })
    return pd.DataFrame(rows)


def forward_returns(m: Market, signals: list[Signal], horizon: int = 30,
                    execution: ExecutionConfig = ExecutionConfig()) -> dict:
    values = []
    for s in signals:
        end = min(len(m) - 1, s.bar + horizon)
        if end <= s.bar:
            continue
        spread = float(m.spread[s.bar])
        entry = execute(float(m.c[s.bar]), spread, s.direction, True, execution)
        exit_px = execute(float(m.c[end]), float(m.spread[end]), -s.direction, False, execution)
        gross = (exit_px - entry) * s.direction
        costs = commission_for(entry, 1, execution) + commission_for(exit_px, 1, execution)
        values.append(gross - costs)
    arr = np.array(values, dtype=float)
    return {
        "horizon_bars": horizon, "count": len(arr),
        "win_rate": float((arr > 0).mean()) if len(arr) else 0.0,
        "mean": float(arr.mean()) if len(arr) else 0.0,
        "median": float(np.median(arr)) if len(arr) else 0.0,
        "profit_factor": float(arr[arr > 0].sum() / -arr[arr <= 0].sum()) if (arr <= 0).any() else 0.0,
    }


def build_regimes(m: Market, train_end: pd.Timestamp) -> tuple[dict[int, str], dict]:
    bps = m.atr / m.c * 10000.0
    train = bps[m.time < train_end]
    q1, q2 = np.nanquantile(train, [1 / 3, 2 / 3])
    regime_map = {}
    for i, value in enumerate(bps):
        regime_map[i] = "low" if value <= q1 else ("medium" if value <= q2 else "high")
    return regime_map, {"train_end": str(train_end), "low_upper_atr_bps": float(q1), "high_lower_atr_bps": float(q2)}


def run(args: argparse.Namespace) -> dict:
    years = [int(x) for x in args.years.split(",")]
    m = load_market(Path(args.data_dir), years)
    train_end = pd.Timestamp(args.train_end, tz="UTC")
    regime_map, regime_def = build_regimes(m, train_end)
    execution = ExecutionConfig(
        model=args.execution_model,
        tick=args.tick_size if args.tick_size is not None else (0.01 if args.execution_model == "pine" else TICK),
        commission_rate=args.commission_rate,
        slippage=args.slippage if args.execution_model == "conservative" else 0.0,
        use_spread=not args.no_spread and args.execution_model == "conservative",
    )

    variants: dict[str, list[Signal]] = {}
    variants["legacy"] = detect_legacy(m)
    variants["exact"] = detect_structured(m, model="exact", rsi_left=2)
    filter_sets = {
        "rsi": QualityConfig(min_rsi_step=0.5, min_rsi_total=1.0),
        "leg_atr": QualityConfig(min_leg_atr=0.15),
        "correction": QualityConfig(min_correction_atr=0.25, min_correction_rsi=1.0, min_correction_bars=3),
        "slope_decay": QualityConfig(require_slope_decay=True),
        "spacing": QualityConfig(max_gap_ratio=3.0),
        "third_leg": QualityConfig(min_third_leg_atr=0.15),
        "price_step": QualityConfig(min_price_step_atr=0.15),
    }
    for name, q in filter_sets.items():
        variants[name] = detect_structured(m, quality=q, model=name, rsi_left=2)
    advanced_q = QualityConfig(
        min_rsi_step=0.5, min_rsi_total=1.0, min_leg_atr=0.15, min_third_leg_atr=0.15,
        min_correction_atr=0.25, min_correction_rsi=1.0, min_correction_bars=3,
        max_gap_ratio=3.0, require_slope_decay=False,
    )
    variants["advanced"] = detect_structured(m, quality=advanced_q, model="advanced", rsi_left=2)
    advanced_decay_q = QualityConfig(
        min_rsi_step=0.5, min_rsi_total=1.0, min_leg_atr=0.15, min_third_leg_atr=0.15,
        min_correction_atr=0.25, min_correction_rsi=1.0, min_correction_bars=3,
        max_gap_ratio=3.0, require_slope_decay=True,
    )
    variants["advanced_decay"] = detect_structured(m, quality=advanced_decay_q, model="advanced_decay", rsi_left=2)

    report: dict = {
        "data": {
            "rows": len(m), "start": str(pd.Timestamp(m.time[0])), "end": str(pd.Timestamp(m.time[-1])),
            "years": years, "spread_median": float(np.median(m.spread)), "spread_p95": float(np.quantile(m.spread, 0.95)),
            "commission_per_side": execution.commission_rate, "slippage": execution.slippage,
            "tick_size": execution.tick, "uses_spread": execution.use_spread,
            "execution_model": execution.model,
        },
        "regimes": regime_def,
        "variants": {},
    }
    trade_frames = {}
    signal_frames = {}
    for name, sigs in variants.items():
        trades = simulate(m, sigs, regime_map, execution)
        leg_trades = explode_legs(trades, execution)
        overall = metrics(trades)
        buy_sigs = sum(s.direction == 1 for s in sigs)
        sell_sigs = sum(s.direction == -1 for s in sigs)
        by_direction = {
            "long": metrics([t for t in trades if t.direction == 1]),
            "short": metrics([t for t in trades if t.direction == -1]),
        }
        by_direction_legs = {
            "long": metrics([t for t in leg_trades if t.direction == 1]),
            "short": metrics([t for t in leg_trades if t.direction == -1]),
        }
        by_regime = {regime: metrics([t for t in trades if t.regime == regime]) for regime in ("low", "medium", "high")}
        by_year = {}
        by_year_legs = {}
        for year in sorted({pd.Timestamp(m.time[t.signal_bar]).year for t in trades}):
            by_year[str(year)] = metrics([t for t in trades if pd.Timestamp(m.time[t.signal_bar]).year == year])
            by_year_legs[str(year)] = metrics([t for t in leg_trades if pd.Timestamp(m.time[t.signal_bar]).year == year])
        train_trades = [t for t in trades if pd.Timestamp(m.time[t.signal_bar]) < train_end]
        test_trades = [t for t in trades if pd.Timestamp(m.time[t.signal_bar]) >= train_end]
        train_legs = [t for t in leg_trades if pd.Timestamp(m.time[t.signal_bar]) < train_end]
        test_legs = [t for t in leg_trades if pd.Timestamp(m.time[t.signal_bar]) >= train_end]
        report["variants"][name] = {
            "signals": {"buy": buy_sigs, "sell": sell_sigs, "total": len(sigs)},
            "comparison_to_legacy": compare_signals(variants["legacy"], sigs),
            "comparison_to_exact": compare_signals(variants["exact"], sigs),
            "overall": overall, "overall_legs": metrics(leg_trades),
            "closed_only": metrics([t for t in trades if not t.forced_close]),
            "closed_only_legs": metrics([t for t in leg_trades if not t.forced_close]),
            "by_direction": by_direction, "by_direction_legs": by_direction_legs,
            "by_regime": by_regime, "by_year": by_year, "by_year_legs": by_year_legs,
            "train": metrics(train_trades), "holdout": metrics(test_trades),
            "train_legs": metrics(train_legs), "holdout_legs": metrics(test_legs),
            "forward_30": forward_returns(m, sigs, 30, execution),
        }
        signal_frames[name] = signal_frame(m, sigs)
        trade_frames[name] = trade_frame(m, trades)
        trade_frames[name + "_legs"] = trade_frame(m, leg_trades)

    out = Path(args.out_dir)
    out.mkdir(parents=True, exist_ok=True)
    (out / "results.json").write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    for name in ("legacy", "exact", "advanced"):
        signal_frames[name].to_csv(out / f"signals_{name}.csv", index=False)
        trade_frames[name].to_csv(out / f"trades_{name}.csv", index=False)
        trade_frames[name + "_legs"].to_csv(out / f"trades_{name}_legs.csv", index=False)
    return report


def parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser()
    p.add_argument("--data-dir", default=".cache/xau-repo/data")
    p.add_argument("--years", default="2021,2022,2023,2024,2025,2026")
    p.add_argument("--train-end", default="2025-01-01")
    p.add_argument("--out-dir", default=".cache/wolf-triple-results")
    p.add_argument("--execution-model", choices=("conservative", "pine"), default="conservative")
    p.add_argument("--tick-size", type=float, default=None,
                   help="Price increment; defaults to 0.001 conservative or 0.01 Pine.")
    p.add_argument("--commission-rate", type=float, default=COMMISSION_RATE,
                   help="Fractional per-side rate; Pine 0.0008%% is 0.000008.")
    p.add_argument("--slippage", type=float, default=SLIPPAGE,
                   help="Adverse price slippage in conservative mode only.")
    p.add_argument("--no-spread", action="store_true", help="Disable spread in conservative mode.")
    return p.parse_args()


if __name__ == "__main__":
    result = run(parse_args())
    print(json.dumps(result["data"], indent=2))
    for name, item in result["variants"].items():
        pf = item["overall"]["profit_factor"]
        print(name, item["signals"], "trades", item["overall"]["trades"],
              "win", round(item["overall"]["win_rate"], 4),
              "pf", None if pf is None else round(pf, 4),
              "net", round(item["overall"]["net_pnl"], 4),
              "dd", round(item["overall"]["max_drawdown"], 4))
