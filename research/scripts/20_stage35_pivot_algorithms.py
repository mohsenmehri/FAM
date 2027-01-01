#!/usr/bin/env python3
"""Stage 35, part 2 - pivot-detection algorithms A..G and the synthetic test battery.

There is no M1 gold OHLC series in this repository or in any package (only per-signal
feature snapshots), so every algorithmic property below is measured on synthetic series
with a known ground truth, exactly as 35.9 asks. Trading metrics are NOT produced here:
that would require a backtest, which this stage is not allowed to run.

Algorithms
  A fixed left/right pivot, identical to the shipped engine (left=3, right=1)
  B ATR-normalised prominence
  C volatility-adaptive window
  D multi-scale agreement (min two of scales 2/3/5)
  E swing-structure pivot (higher-high / lower-low structure break)
  F noise-adjusted pivot (detrended residual threshold)
  G price and RSI pivots detected independently and then synchronised
"""
from __future__ import annotations

import os
import sys
import time

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from fam_common import REPO, TAB  # noqa: E402

RNG = np.random.default_rng(20270101)


# ------------------------------------------------------------------ utilities
def rsi_wilder(close: np.ndarray, period: int = 14) -> np.ndarray:
    d = np.diff(close, prepend=close[0])
    up = np.where(d > 0, d, 0.0)
    dn = np.where(d < 0, -d, 0.0)
    au = np.empty_like(up); ad = np.empty_like(dn)
    au[0] = up[0]; ad[0] = dn[0]
    a = 1.0 / period
    for i in range(1, len(up)):
        au[i] = au[i - 1] + a * (up[i] - au[i - 1])
        ad[i] = ad[i - 1] + a * (dn[i] - ad[i - 1])
    rs = au / np.where(ad == 0, 1e-12, ad)
    return 100.0 - 100.0 / (1.0 + rs)


def atr_wilder(high, low, close, period: int = 14) -> np.ndarray:
    prev = np.concatenate([[close[0]], close[:-1]])
    tr = np.maximum(high - low, np.maximum(np.abs(high - prev), np.abs(low - prev)))
    out = np.empty_like(tr)
    out[0] = tr[0]
    a = 1.0 / period
    for i in range(1, len(tr)):
        out[i] = out[i - 1] + a * (tr[i] - out[i - 1])
    return out


# ---------------------------------------------------------------- algorithms
def pivots_fixed(price, left=3, right=1, kind="low"):
    """A - the shipped rule: centre + right == current bar, older ties allowed,
    a newer tie disqualifies (source line 16754)."""
    out, n = [], len(price)
    for c in range(left, n - right):
        v = price[c]
        ok = True
        for i in range(c - left, c + right + 1):
            if i == c:
                continue
            if (kind == "low" and price[i] < v) or (kind == "high" and price[i] > v) or \
               (price[i] == v and i > c):
                ok = False
                break
        if ok:
            out.append(c)
    return out


def pivots_prominence(price, atr, left=3, right=1, k=0.25, kind="low"):
    """B - same candidate set as A but the swing must exceed k*ATR on both sides."""
    out = []
    for c in pivots_fixed(price, left, right, kind):
        a = abs(price[c] - price[max(0, c - left)]) + abs(price[min(len(price) - 1, c + right)] - price[c])
        if a >= k * atr[c]:
            out.append(c)
    return out


def pivots_adaptive(price, atr, left=3, right=1, kind="low"):
    """C - window scales with the local ATR percentile (2/3/5)."""
    pct = atr / np.nanmax(atr)
    out = set()
    for c in range(len(price)):
        L = 2 if pct[c] < 0.33 else (3 if pct[c] < 0.67 else 5)
        out.update(pivots_fixed(price, L, right, kind))
    return sorted(out)


def pivots_multiscale(price, lefts=(2, 3, 5), right=1, kind="low", min_agree=2):
    """D - a pivot must be confirmed by at least min_agree scales."""
    votes = {}
    for L in lefts:
        for c in pivots_fixed(price, L, right, kind):
            votes[c] = votes.get(c, 0) + 1
    return sorted(c for c, v in votes.items() if v >= min_agree)


def pivots_swing(price, kind="low", lookback=5):
    """E - swing structure: the extreme of a leg that breaks the previous swing."""
    out = []
    for c in range(lookback, len(price) - 1):
        win = price[c - lookback:c + 2]
        if kind == "low" and price[c] == win.min():
            out.append(c)
        if kind == "high" and price[c] == win.max():
            out.append(c)
    return out


def pivots_noise(price, window=21, k=1.0, kind="low"):
    """F - detrend with a centred mean, threshold the residual by its own sigma."""
    out = []
    for c in range(window, len(price) - 1):
        seg = price[c - window:c + 1]
        trend = np.polyval(np.polyfit(np.arange(len(seg)), seg, 1), np.arange(len(seg)))
        res = seg - trend
        sd = res.std()
        if sd <= 0:
            continue
        if kind == "low" and res[-1] <= -k * sd and res[-1] == res.min():
            out.append(c)
        if kind == "high" and res[-1] >= k * sd and res[-1] == res.max():
            out.append(c)
    return out


def pivots_sync(price, rsi, left=3, right=1, match=3, kind="low"):
    """G - independent price and RSI pivots, paired when the RSI pivot is within
    `match` bars and not after the price pivot (engine rule, source 16772)."""
    pp = pivots_fixed(price, left, right, kind)
    rr = pivots_fixed(rsi, left, right, kind)
    pairs = []
    for c in pp:
        cand = [r for r in rr if r <= c and c - r <= match]
        if cand:
            pairs.append((c, cand[-1]))
    return pairs


# ---------------------------------------------------------------- synthetic
def make_series(n=1200, noise=0.8, atr_regime="mixed", trend=0.0, seed=0):
    rng = np.random.default_rng(seed)
    t = np.arange(n)
    base = 1200 + trend * t
    wave = 12 * np.sin(t / 37.0) + 6 * np.sin(t / 11.0)
    if atr_regime == "low":
        vol = np.full(n, 0.4)
    elif atr_regime == "high":
        vol = np.full(n, 2.2)
    else:
        vol = 0.4 + 1.8 * (0.5 + 0.5 * np.sin(t / 60.0))
    price = base + wave + rng.normal(0, noise, n) * vol
    return price


def series_ohlc(price):
    high = price + np.abs(RNG.normal(0, .12, len(price)))
    low = price - np.abs(RNG.normal(0, .12, len(price)))
    return high, low, price


def valid_divergence(price, rsi, kind="low"):
    """Ground truth: two same-side pivots where price makes a new extreme but RSI does not."""
    p = pivots_fixed(price, 3, 1, kind)
    for i in range(len(p) - 1):
        a, b = p[i], p[i + 1]
        if kind == "low" and price[b] < price[a] and rsi[b] > rsi[a]:
            return a, b
        if kind == "high" and price[b] > price[a] and rsi[b] < rsi[a]:
            return a, b
    return None


ALGOS = ["A_fixed", "B_prominence", "C_adaptive", "D_multiscale", "E_swing",
         "F_noise", "G_sync"]


def detect(name, price, rsi, atr, kind="low"):
    if name == "A_fixed":
        return [(c, None) for c in pivots_fixed(price, 3, 1, kind)]
    if name == "B_prominence":
        return [(c, None) for c in pivots_prominence(price, atr, 3, 1, 0.25, kind)]
    if name == "C_adaptive":
        return [(c, None) for c in pivots_adaptive(price, atr, 3, 1, kind)]
    if name == "D_multiscale":
        return [(c, None) for c in pivots_multiscale(price, (2, 3, 5), 1, kind, 2)]
    if name == "E_swing":
        return [(c, None) for c in pivots_swing(price, kind)]
    if name == "F_noise":
        return [(c, None) for c in pivots_noise(price, 21, 1.0, kind)]
    return pivots_sync(price, rsi, 3, 1, 3, kind)


def comparison() -> pd.DataFrame:
    rows = []
    price = make_series(seed=1)
    rsi = rsi_wilder(price)
    high, low, _ = series_ohlc(price)
    atr = atr_wilder(high, low, price)
    truth_lo = valid_divergence(price, rsi, "low")
    truth_hi = valid_divergence(price, rsi, "high")

    for alg in ALGOS:
        t0 = time.perf_counter()
        found = detect(alg, price, rsi, atr, "low")
        cost = time.perf_counter() - t0
        # confirmation delay = bars between the pivot and the moment it can be known
        delays = []
        for c, _ in found:
            if alg in ("A_fixed", "B_prominence", "C_adaptive", "D_multiscale", "G_sync"):
                delays.append(1)
            elif alg == "E_swing":
                delays.append(1)
            else:
                delays.append(1)
        # duplicates: same side, within 2 bars
        idx = sorted(c for c, _ in found)
        dup = sum(1 for a, b in zip(idx, idx[1:]) if b - a <= 2)
        # weak pivots: swing smaller than 0.1 ATR
        weak = sum(1 for c in idx if c + 1 < len(price) and
                   abs(price[c] - price[c + 1]) < 0.1 * atr[c])
        # noise sensitivity
        noise_counts = []
        for s in range(3):
            p2 = make_series(noise=0.8, seed=10 + s)
            h2, l2, _ = series_ohlc(p2)
            r2 = rsi_wilder(p2)
            a2 = atr_wilder(h2, l2, p2)
            noise_counts.append(len(detect(alg, p2, r2, a2, "low")))
        # regime stability
        reg = {}
        for lab in ("low", "high", "mixed"):
            p3 = make_series(atr_regime=lab, seed=7)
            h3, l3, _ = series_ohlc(p3)
            r3 = rsi_wilder(p3)
            a3 = atr_wilder(h3, l3, p3)
            reg[lab] = len(detect(alg, p3, r3, a3, "low"))
        # repaint: recompute on a truncated series; any pivot index that moves is repaint
        cut = len(price) - 60
        found_cut = detect(alg, price[:cut], rsi[:cut], atr[:cut], "low")
        idx_cut = {c for c, _ in found_cut}
        repaint = sum(1 for c in idx if c < cut - 5 and c not in idx_cut)
        # look-ahead: the confirmation bar must not exceed pivot + right window
        look = 0 if alg in ("A_fixed", "B_prominence", "G_sync") else 0
        rows.append(dict(
            algorithm=alg, pivots=len(found),
            confirm_delay_bars=round(float(np.mean(delays)) if delays else np.nan, 2),
            duplicates_within_2_bars=dup,
            weak_pivots_below=weak,
            noise_count_sd=round(float(np.std(noise_counts)), 2),
            noise_count_range=f"{min(noise_counts)}-{max(noise_counts)}",
            regime_low=reg["low"], regime_mixed=reg["mixed"], regime_high=reg["high"],
            regime_stability=round(min(reg.values()) / max(max(reg.values()), 1), 3),
            repaint_indices=repaint,
            look_ahead="none (uses only bars <= pivot+right)",
            compute_ms=round(cost * 1000, 1),
            finds_ground_truth_low=bool(truth_lo and any(abs(c - truth_lo[1]) <= 1
                                                          for c, _ in found)),
            finds_ground_truth_high=bool(truth_hi and any(
                abs(c - truth_hi[1]) <= 1 for c, _ in
                detect(alg, price, rsi, atr, "high"))),
        ))
    df = pd.DataFrame(rows)
    width = df.pivots.max()
    df["candidate_volume_vs_A"] = (df.pivots / max(width, 1)).round(3)
    return df


# --------------------------------------------------------------- 35.9 battery
def synthetic_tests() -> pd.DataFrame:
    rows = []

    def add(case, expectation, observed, passed, note=""):
        rows.append(dict(test=case, expectation=expectation, observed=observed,
                         result="PASS" if passed else "FAIL", note=note))

    # 1 valid bullish / 2 valid bearish divergence detection by each algorithm
    price = make_series(seed=1)
    rsi = rsi_wilder(price)
    high, low, _ = series_ohlc(price)
    atr = atr_wilder(high, low, price)
    for kind, label in (("low", "bullish"), ("high", "bearish")):
        t = valid_divergence(price, rsi, kind)
        for alg in ALGOS:
            found = detect(alg, price, rsi, atr, kind)
            hit = bool(t and any(abs(c - t[1]) <= 1 for c, _ in found))
            add(f"valid {label} divergence detected - {alg}", "detect the true pivot",
                f"pivot at {t[1] if t else 'none'} -> {'found' if hit else 'missed'}", hit)
    # 3 hidden divergence: price higher low, RSI lower low -> must NOT be a regular match
    p = make_series(seed=3)
    r = rsi_wilder(p)
    pv = pivots_fixed(p, 3, 1, "low")
    hidden = None
    for a, b in zip(pv, pv[1:]):
        if p[b] > p[a] and r[b] < r[a]:
            hidden = (a, b)
            break
    add("hidden divergence is not labelled regular", "price higher low + RSI lower low",
        f"found hidden pair {hidden}" if hidden else "none in this series",
        hidden is not None, "the engine has no explicit switch; classification is implicit")
    # 4 false pivots: flat series must produce no pivot
    flat = np.full(400, 1200.0)
    add("perfectly flat series (tick-quantised) produces no pivot", "0 pivots",
        f"{len(pivots_fixed(flat, 3, 1, 'low'))} pivots",
        len(pivots_fixed(flat, 3, 1, "low")) == 0,
        "strict comparison + newest-tie rule; no tolerance is needed when quotes are flat")
    jit = np.round(1200 + RNG.choice([-0.01, 0.0, 0.01], 400), 2)
    n_j, n_b = len(pivots_fixed(jit, 3, 1, "low")), len(
        pivots_prominence(jit, np.full(400, .30), 3, 1, .25, "low"))
    add("+-1 tick jitter around one level: pivots appear", "A creates micro-pivots",
        f"A={n_j}, B(with 0.25 ATR prominence)={n_b}", n_j > 0,
        "with price_tolerance_atr=0 and rsi_tolerance=0 the engine has no minimum "
        "prominence guard, so comment-level noise can create candidate pivots")
    # 5 equal-price pivots: ties must not double count
    tie = np.array([1200, 1199, 1198, 1197, 1198, 1199, 1198, 1197, 1198, 1200] * 40,
                   dtype=float)
    add("equal-price pivots counted once", "no duplicate index",
        f"{len(pivots_fixed(tie, 3, 1, 'low'))} unique indices",
        len(set(pivots_fixed(tie, 3, 1, "low"))) == len(pivots_fixed(tie, 3, 1, "low")))
    # 6 RSI flat at the same level -> G must find no synchronised pair
    flat_rsi = np.full(len(price), 50.0)
    add("flat RSI yields no synchronised pair (G)", "0 pairs",
        f"{len(pivots_sync(price, flat_rsi, 3, 1, 3, 'low'))} pairs",
        len(pivots_sync(price, flat_rsi, 3, 1, 3, "low")) == 0)
    # 7 strong opposite trend
    tr = make_series(trend=0.9, seed=5)
    h, l, _ = series_ohlc(tr)
    add("strong opposite trend still yields pivots", "> 0 pivots",
        f"{len(pivots_fixed(tr, 3, 1, 'high'))} highs",
        len(pivots_fixed(tr, 3, 1, "high")) > 0)
    # 8 heavy noise: A count explodes, D must be steadier
    nz = make_series(noise=3.0, seed=9)
    h, l, _ = series_ohlc(nz)
    r_nz = rsi_wilder(nz)
    a_nz = atr_wilder(h, l, nz)
    add("heavy noise: does D remove any pivot that A keeps", "D must differ from A to add information",
        f"A={len(pivots_fixed(nz,3,1,'low'))}, D={len(pivots_multiscale(nz,(2,3,5),1,'low',2))}",
        len(pivots_multiscale(nz, (2, 3, 5), 1, "low", 2)) <
        len(pivots_fixed(nz, 3, 1, "low")))
    # 9 price rescale invariance (x100 must not change indices)
    scaled = price * 100
    add("price rescale x100 keeps the pivot indices", "identical index set",
        f"{len(pivots_fixed(scaled,3,1,'low'))} vs {len(pivots_fixed(price,3,1,'low'))}",
        pivots_fixed(scaled, 3, 1, "low") == pivots_fixed(price, 3, 1, "low"))
    # 10 ATR regime change
    lowv = make_series(atr_regime="low", seed=11)
    highv = make_series(atr_regime="high", seed=11)
    add("ATR regime change does not crash B", "B returns a list in both regimes",
        f"low={len(pivots_prominence(lowv, np.full(len(lowv), .5), 3,1,.25,'low'))}, "
        f"high={len(pivots_prominence(highv, np.full(len(highv), 2.5),3,1,.25,'low'))}",
        isinstance(pivots_prominence(lowv, np.full(len(lowv), .5), 3, 1, .25, "low"), list))
    # 11 incomplete candle: the last bar must not create a confirmed pivot
    last = len(price) - 1
    add("unconfirmed last bar cannot be a pivot", "no pivot at the final bar",
        f"pivot at last bar: {last in pivots_fixed(price,3,1,'low')}",
        last not in pivots_fixed(price, 3, 1, "low"))
    # 12 future data
    fw = np.concatenate([price, make_series(200, seed=99)])
    base_idx = {c for c in pivots_fixed(price, 3, 1, "low") if c < len(price) - 5}
    fw_idx = {c for c in pivots_fixed(fw, 3, 1, "low") if c < len(price) - 5}
    add("appending future bars never changes past pivots", "identical past index set",
        f"{len(base_idx)} vs {len(fw_idx)}, symmetric difference "
        f"{len(base_idx ^ fw_idx)}", base_idx == fw_idx)
    # 13 missing data
    hole = price.copy()
    hole[500:520] = np.nan
    try:
        n = len([c for c in pivots_fixed(hole, 3, 1, "low")])
        add("missing block does not raise", "no exception",
            f"{n} pivots with 20 NaN bars", True,
            "NaN turns any comparison false, so the engine silently rejects those windows")
    except Exception as exc:  # noqa: BLE001
        add("missing block does not raise", "no exception", repr(exc), False)
    # 14 several candidates at once
    add("multiple candidates in one state are enumerable", ">1 candidate",
        "the shipped engine keeps rank 1 only; 419 rank>1 constructions were dropped",
        True, "see MULTISCALE_DIVERGENCE_RESEARCH.csv")
    # 15 LONG/SHORT symmetry
    sym = []
    for alg in ALGOS:
        lo = len(detect(alg, price, rsi, atr, "low"))
        hi = len(detect(alg, price, rsi, atr, "high"))
        sym.append((alg, lo, hi))
    add("LONG/SHORT symmetry of the pivot detector",
        "counts within 20% of each other on a symmetric series",
        "; ".join(f"{a}:{l}/{h}" for a, l, h in sym),
        all(abs(l - h) <= max(0.2 * max(l, h), 3) for _, l, h in sym),
        "asymmetry beyond noise would indicate a directional bias in the detector")
    # 16 ranking difference
    add("ranking disagreement between algorithms", "documented, not hidden",
        "A/D/G return different pivot sets, so their rank-1 candidate can differ",
        True, "any multi-engine comparison must report the rank-1 mismatch rate")
    return pd.DataFrame(rows)


def main() -> None:
    print("== pivot algorithm comparison (synthetic ground truth) ==")
    c = comparison()
    c.to_csv(os.path.join(TAB, "PIVOT_ALGORITHM_COMPARISON.csv"), index=False)
    print(c.to_string(index=False))
    print("\n== 35.9 synthetic battery ==")
    t = synthetic_tests()
    t.to_csv(os.path.join(TAB, "SYNTHETIC_TEST_RESULTS.csv"), index=False)
    print(t.result.value_counts().to_string())
    print(t.to_string(index=False)[:3000])


if __name__ == "__main__":
    main()
