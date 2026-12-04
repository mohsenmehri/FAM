#!/usr/bin/env python3
"""
sim_triple.py — end-to-end simulation of the v3.9 triple-divergence pipeline.

Instead of testing f_tdiv() in isolation, this reproduces the WHOLE chain the
script runs, in the same order:

    bars → pivot high/low (left/right) → RSI gate → ring buffer (max 3)
         → f_tdiv()  → quality

and then reports, for a synthetic market with deliberately planted triple
divergences, how many are actually detected and — when one is missed — which
single condition rejected it.

This is how we find out whether the *defaults* are too strict, which a unit test
of f_tdiv() alone can never show.

Run: python3 tools/sim_triple.py
"""

import sys

# ── defaults exactly as in the script ────────────────────────────────────────
PIVOT_TYPE = {"Major": (8, 5), "Mid Major": (5, 3), "Minor": (3, 2), "Super Minor": (2, 2)}
L_DEF, R_DEF = PIVOT_TYPE["Major"]
RSI_HI_GATE = 60
RSI_LO_GATE = 40

TDIV_MIN_PRC = 0.15
TDIV_MIN_RSI = 2.0
TDIV_MIN_LEG = 4
TDIV_MAX_LEG = 60
TDIV_MAX_SPAN = 120
EQ_ATR = 0.05
EQ_RSI = 0.6


def pivot_high(src, i, left, right):
    """ta.pivothigh(src, left, right) at bar i (needs i >= right)."""
    if i < right or i - right - left < 0:
        return None
    p = i - right
    v = src[p]
    for k in range(p - left, p + right + 1):
        if k == p:
            continue
        if src[k] >= v:
            return None
    return (src[p], p)


def pivot_low(src, i, left, right):
    if i < right or i - right - left < 0:
        return None
    p = i - right
    v = src[p]
    for k in range(p - left, p + right + 1):
        if k == p:
            continue
        if src[k] <= v:
            return None
    return (src[p], p)


def f_tdiv(p1, p2, p3, r1, r2, r3, i1, i2, i3, is_bull, atrv,
           use=True, mode="Regular", min_prc=TDIV_MIN_PRC, min_rsi=TDIV_MIN_RSI,
           min_leg=TDIV_MIN_LEG, max_leg=TDIV_MAX_LEG, max_span=TDIV_MAX_SPAN):
    """1:1 port of f_tdiv(), returning also WHY it failed."""
    if not use:
        return False, 0.0, 0, "switch off"
    if atrv <= 0:
        return False, 0.0, 0, "atr<=0"
    if None in (p1, p2, p3, r1, r2, r3, i1, i2, i3):
        return False, 0.0, 0, "missing pivot (buffer < 3)"
    if not (i1 < i2 < i3):
        return False, 0.0, 0, "pivot order"
    step_p = min_prc * atrv
    leg1, leg2 = i2 - i1, i3 - i2
    if leg1 < min_leg or leg2 < min_leg:
        return False, 0.0, 0, f"leg too short ({leg1},{leg2} < {min_leg})"
    if leg1 > max_leg or leg2 > max_leg:
        return False, 0.0, 0, f"leg too long ({leg1},{leg2} > {max_leg})"
    if (i3 - i1) > max_span:
        return False, 0.0, 0, f"span too wide ({i3-i1} > {max_span})"
    dP21 = (p1 - p2) if is_bull else (p2 - p1)
    dP32 = (p2 - p3) if is_bull else (p3 - p2)
    dR21 = (r2 - r1) if is_bull else (r1 - r2)
    dR32 = (r3 - r2) if is_bull else (r2 - r3)
    eq_p, eq_r = EQ_ATR * atrv, EQ_RSI
    pr_reg = dP21 >= -eq_p and dP32 >= -eq_p and (dP21 > 0 or dP32 > 0)
    rs_reg = dR21 >= -eq_r and dR32 >= -eq_r and (dR21 > 0 or dR32 > 0)
    pr_hid = -dP21 >= -eq_p and -dP32 >= -eq_p and (dP21 < 0 or dP32 < 0)
    rs_hid = -dR21 >= -eq_r and -dR32 >= -eq_r and (dR21 < 0 or dR32 < 0)
    kind = 0
    if mode in ("Regular", "Both") and pr_reg and rs_reg:
        kind = 1
    elif mode in ("Hidden", "Both") and pr_hid and rs_hid:
        kind = 2
    else:
        if not pr_reg:
            return False, 0.0, 0, (f"price not higher-high ({dP21:+.3f},{dP32:+.3f}, tol {eq_p:.3f})")
        return False, 0.0, 0, (f"RSI not lower-high ({dR21:+.2f},{dR32:+.2f}, tol {eq_r})")
    p_str = min(1.0, min(abs(dP21), abs(dP32)) / step_p) if step_p > 0 else 1.0
    r_str = min(1.0, min(abs(dR21), abs(dR32)) / min_rsi) if min_rsi > 0 else 1.0
    q = 0.5 * p_str + 0.5 * r_str
    clean = ((dP21 > eq_p and dP32 > eq_p and dR21 > eq_r and dR32 > eq_r) or
             (dP21 < -eq_p and dP32 < -eq_p and dR21 < -eq_r and dR32 < -eq_r))
    if not clean:
        q *= 0.85
    if kind == 2:
        q *= 0.7
    return True, min(1.0, max(0.0, q)), kind, "ok"


def rsi_series(series, n=14):
    """Wilder RSI, close enough for a structural test."""
    out = [None] * len(series)
    gains = [0.0] * len(series)
    losses = [0.0] * len(series)
    for i in range(1, len(series)):
        d = series[i] - series[i - 1]
        gains[i] = max(d, 0.0)
        losses[i] = max(-d, 0.0)
    ag = al = None
    for i in range(1, len(series)):
        if i < n:
            continue
        if ag is None:
            ag = sum(gains[1:n + 1]) / n
            al = sum(losses[1:n + 1]) / n
        else:
            ag = (ag * (n - 1) + gains[i]) / n
            al = (al * (n - 1) + losses[i]) / n
        out[i] = 100.0 if al == 0 else 100.0 - 100.0 / (1.0 + ag / al)
    return out


def build_market():
    """A deterministic market with three rising highs and falling RSI highs.

    peak1 < peak2 < peak3 in price, while each ascent gets SLOWER (0.075 →
    0.065 → 0.030 per bar), so the 14-bar RSI at the three highs steps down.
    Leg distances are realistic: 42 and 38 bars, span 80.
    """
    segs = [
        (34, +0.075),   # rise to peak 1  (fast  → high RSI)
        (10, -0.120),   # dip
        (30, +0.065),   # rise to peak 2  (higher price, slower → lower RSI)
        (10, -0.140),   # dip
        (28, +0.055),   # rise to peak 3  (highest price, slowest → lowest RSI)
        (14, -0.150),   # drop
        (16, +0.020),   # drift
    ]
    px = [100.0]
    for n, step in segs:
        for _ in range(n):
            px.append(px[-1] + step)
    return px


def main():
    px = build_market()
    rsi = rsi_series(px)
    atr = 0.5   # price units: 0.15 x 0.5 = 0.075 for a min step
    left, right = L_DEF, R_DEF

    buf_sP, buf_sR, buf_sI = [], [], []
    buf_bP, buf_bR, buf_bI = [], [], []

    evt_bar = None      # v3.9e: one event per pattern
    hits, misses = [], []
    for i in range(len(px)):
        if i < right:
            continue
        ph = pivot_high(px, i, left, right)
        pl = pivot_low(px, i, left, right)
        piv_bar = i - right
        r_at_piv = rsi[piv_bar]
        if r_at_piv is None:
            continue
        # FIX v3.9e: a pivot is only pushed when it is NEW. Without this the
        # same pivot filled the whole ring buffer.
        new_t = ph is not None and (not buf_sI or ph[1] != buf_sI[-1])
        new_b = pl is not None and (not buf_bI or pl[1] != buf_bI[-1])
        if new_t and r_at_piv >= RSI_HI_GATE:
            buf_sP.append(ph[0]); buf_sR.append(r_at_piv); buf_sI.append(ph[1])
            while len(buf_sP) > 3:
                buf_sP.pop(0); buf_sR.pop(0); buf_sI.pop(0)
        if new_b and r_at_piv <= RSI_LO_GATE:
            buf_bP.append(pl[0]); buf_bR.append(r_at_piv); buf_bI.append(pl[1])
            while len(buf_bP) > 3:
                buf_bP.pop(0); buf_bR.pop(0); buf_bI.pop(0)

        if len(buf_sP) >= 3:
            ok, q, k, why = f_tdiv(buf_sP[-3], buf_sP[-2], buf_sP[-1],
                                   buf_sR[-3], buf_sR[-2], buf_sR[-1],
                                   buf_sI[-3], buf_sI[-2], buf_sI[-1],
                                   False, atr)
            if ok:
                if buf_sI[-1] != evt_bar:      # dedupe like the script
                    evt_bar = buf_sI[-1]
                    hits.append((buf_sI[-1], q))
            else:
                misses.append((i, why))

    print(f"bars={len(px)}  bearish pivots stored at end={len(buf_sP)}")
    print(f"triples detected (one per pattern)={len(hits)}")
    if hits:
        print("  detections:", hits[:5])
    print(f"bars where a triple was tested and rejected={len(misses)}")
    if misses:
        from collections import Counter
        c = Counter(reason.split("(")[0] for _, reason in misses)
        for reason, n in c.most_common():
            print(f"  {n:4d}x  {reason}")

    ok = len(hits) > 0
    print()
    print("RESULT:", "the pipeline CAN find a triple" if ok else
          "WITH THESE DEFAULTS THE PIPELINE FINDS NOTHING")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
