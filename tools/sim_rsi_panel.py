#!/usr/bin/env python3
"""
sim_rsi_panel.py — how often does the v4.0 RSI-native panel actually draw?

This is the question that decided the last seven rounds: the script "worked",
but the chart was empty, and an empty chart is indistinguishable from a broken
script. So the panel is measured before it is delivered.

The simulation is a 1:1 port of the Pine, on synthetic price that has the
statistics of 1-minute gold (ATR-scaled random walk plus an occasional trend):

    VA-RSI      : the exact formula from the Pine file
    pal            ta.pivothigh(rsi1, L, R) / ta.pivotlow, including the
                    fact that Pine repeats the same pivot on several bars
                    (the dedupe is modelled too)
    f_tdiv      : copied rule for rule from strategy/VA-RSI-Divergence-Panel-v4.pine
    scan        : every consecutive window of three peaks, newest-first

It reports, per configuration, how many bearish and bullish triples are drawn
per 1000 bars, and which gate rejected everything when the answer is zero.

Run: python3 tools/sim_rsi_panel.py [bars]
"""

import random
import sys

BARS = int(sys.argv[1]) if len(sys.argv) > 1 else 4000


# ─────────────────────────────────────────────────────────────── VA-RSI
def va_rsi(closes, atr):
    """Exact port of the Pine: ATR-normalised close change, EMA up / EMA down."""
    n = len(closes)
    up = [0.0] * n
    dn = [0.0] * n
    for i in range(1, n):
        ad = (closes[i] - closes[i - 1]) / atr[i] if atr[i] > 0 else 0.0
        up[i] = max(ad, 0.0)
        dn[i] = abs(min(ad, 0.0))
    a_up = ema(up, 14)
    a_dn = ema(dn, 14)
    out = []
    for i in range(n):
        r = a_up[i] / a_dn[i] if a_dn[i] > 0 else 100.0
        out.append(100.0 - 100.0 / (1.0 + r))
    return out


def ema(vals, length):
    k = 2.0 / (length + 1.0)
    out, prev = [], None
    for v in vals:
        prev = v if prev is None else v * k + prev * (1 - k)
        out.append(prev)
    return out


def atr_series(closes, length=14):
    """No real highs/lows in the simulation, so |close-close| stands in for TR."""
    tr = [0.0] + [abs(closes[i] - closes[i - 1]) for i in range(1, len(closes))]
    return ema(tr, length)


# ──────────────────────────────────────────────────────────── pivots
def pivots(series, left, right, kind):
    """ta.pivothigh / ta.pivotlow, including Pine's repeat-until-deduped noise.

    Pine returns the pivot value on EVERY bar for `right` bars after the peak,
    which is why the Pine file compares bar indices before storing. The same
    filter is applied here.
    """
    out = []          # (bar_index, value)
    last_bar = -10 ** 9
    n = len(series)
    for t in range(left + right, n):
        centre = t - right           # the candidate peak bar
        v = series[centre]
        if kind == "high":
            if all(v >= series[centre - j] for j in range(1, left + 1)) and \
               all(v > series[centre + j] for j in range(1, right + 1)):
                if centre != last_bar:
                    out.append((centre, v))
                    last_bar = centre
        else:
            if all(v <= series[centre - j] for j in range(1, left + 1)) and \
               all(v < series[centre + j] for j in range(1, right + 1)):
                if centre != last_bar:
                    out.append((centre, v))
                    last_bar = centre
    return out


# ───────────────────────────────────────────────── f_tdiv (verbatim)
def f_tdiv(p1, p2, p3, r1, r2, r3, i1, i2, i3, bull, o1, o2, o3, *,
           min_gap=2, max_span=200, max_age=300, gate="Any RSI",
           strict_mid=True, allow_equal=True, min_rsi_delta=0.5, now=None):
    q = 0.0
    ok_na = None not in (p1, p2, p3, r1, r2, r3, i1, i2, i3)
    ok_ord = i1 < i2 < i3
    ok_gap = (i2 - i1) >= min_gap and (i3 - i2) >= min_gap
    ok_span = (i3 - i1) <= max_span
    ok_age = (now - i3) <= max_age
    ok_zone = (gate == "Any RSI"
               or (gate == "Over/Under zone" and (o1 and o2 and o3))
               or (gate == "Mid zone" and not (o1 or o2 or o3)))
    if ok_na and ok_ord and ok_gap and ok_span and ok_age and ok_zone:
        if bull:
            pr_strict = p1 > p2 and p2 > p3
            pr_loose = p1 > p3
            pr_ok = pr_strict if strict_mid else pr_loose
            rs_strict = (r1 >= r2 and r2 >= r3) if allow_equal else (r1 > r2 and r2 > r3)
            rs_loose = (r1 >= r3) if allow_equal else (r1 > r3 + min_rsi_delta)
            rs_ok = rs_strict if strict_mid else rs_loose
            if pr_ok and rs_ok:
                depth = min(r1 - r2, r2 - r3) if strict_mid else r1 - r3
                q = 1.0 + min(1.0, depth / 10.0)
        else:
            pr_strict = p1 < p2 and p2 < p3
            pr_loose = p1 < p3
            pr_ok = pr_strict if strict_mid else pr_loose
            rs_strict = (r1 <= r2 and r2 <= r3) if allow_equal else (r1 < r2 and r2 < r3)
            rs_loose = (r1 <= r3) if allow_equal else (r1 < r3 - min_rsi_delta)
            rs_ok = rs_strict if strict_mid else rs_loose
            if pr_ok and rs_ok:
                depth = min(r2 - r1, r3 - r2) if strict_mid else r3 - r1
                q = 1.0 + min(1.0, depth / 10.0)
    return q


# ─────────────────────────────────────────────────────── the panel
def run(closes, rsi, *, left=5, right=2, buf=6, gate="Any RSI", strict_mid=True,
        allow_equal=True, min_gap=2, max_span=200, max_age=300,
        hh1=70, ll1=30, want="bear"):
    atr = atr_series(closes)
    highs = pivots(rsi, left, right, "high")
    lows = pivots(rsi, left, right, "low")

    src = highs if want == "bear" else lows
    R, P, I, O = [], [], [], []
    drawn = 0
    rejects = {"gap": 0, "span": 0, "order": 0, "price": 0, "rsi": 0, "zone": 0}
    for (bi, rv) in src:
        R.append(rv)
        P.append(closes[bi])
        I.append(bi)
        O.append(rv >= hh1 if want == "bear" else rv <= ll1)
        while len(R) > buf:
            R.pop(0); P.pop(0); I.pop(0); O.pop(0)
        if len(R) < 3:
            continue
        best = 0.0
        for k in range(len(R) - 3, -1, -1):
            q = f_tdiv(P[k], P[k + 1], P[k + 2], R[k], R[k + 1], R[k + 2],
                       I[k], I[k + 1], I[k + 2], want == "bull", O[k], O[k + 1], O[k + 2],
                       min_gap=min_gap, max_span=max_span, max_age=max_age,
                       gate=gate, strict_mid=strict_mid, allow_equal=allow_equal,
                       now=bi)
            if q > best:
                best = q
            elif q == 0.0:
                # why did this window fail? (only for reporting)
                p1, p2, p3 = P[k], P[k + 1], P[k + 2]
                r1, r2, r3 = R[k], R[k + 1], R[k + 2]
                i1, i2, i3 = I[k], I[k + 1], I[k + 2]
                if not (i1 < i2 < i3):
                    rejects["order"] += 1
                elif (i2 - i1) < min_gap or (i3 - i2) < min_gap:
                    rejects["gap"] += 1
                elif (i3 - i1) > max_span:
                    rejects["span"] += 1
                elif gate == "Over/Under zone" and not (O[k] and O[k + 1] and O[k + 2]):
                    rejects["zone"] += 1
                elif want == "bear" and not (p1 < p2 < p3):
                    rejects["price"] += 1
                elif want == "bear" and not (r1 <= r2 <= r3):
                    rejects["rsi"] += 1
                elif want == "bull" and not (p1 > p2 > p3):
                    rejects["price"] += 1
                elif want == "bull" and not (r1 >= r2 >= r3):
                    rejects["rsi"] += 1
        if best > 0.0:
            drawn += 1
    return drawn, len(highs), len(lows), rejects


def make_closes(n, seed=7):
    """Gold-like: ~0.01 ATR, mild trending regimes so highs and lows both occur."""
    rnd = random.Random(seed)
    px, drift, out = 2000.0, 0.0, []
    for i in range(n):
        if i % 120 == 0:
            drift = rnd.gauss(0, 0.00012)
        px += rnd.gauss(drift * 2000, 0.9)
        out.append(px)
    return out


def main():
    closes = make_closes(BARS)
    rsi = va_rsi(closes, atr_series(closes))
    print(f"synthetic series: {BARS} bars, price {min(closes):.1f}..{max(closes):.1f}, "
          f"RSI {min(rsi):.1f}..{max(rsi):.1f}\n")

    hdr = f"{'pivot L/R':>10} {'buf':>4} {'gate':>16} {'strict':>7} {'bear/1k':>8} {'bull/1k':>8}"
    print(hdr)
    print("-" * len(hdr))

    rows = []
    for (l, r) in [(5, 2), (3, 2), (8, 5)]:
        for buf in (6,):
            for gate in ("Any RSI", "Over/Under zone"):
                for strict in (True, False):
                    db, nh, nl, rb = run(closes, rsi, left=l, right=r, buf=buf,
                                         gate=gate, strict_mid=strict, want="bear")
                    du, _, _, ru = run(closes, rsi, left=l, right=r, buf=buf,
                                       gate=gate, strict_mid=strict, want="bull")
                    fb = db / BARS * 1000
                    fu = du / BARS * 1000
                    rows.append((l, r, buf, gate, strict, fb, fu, rb, ru, nh, nl))
                    print(f"{l:>4}/{r:<5} {buf:>4} {gate:>16} {str(strict):>7} "
                          f"{fb:>8.2f} {fu:>8.2f}")

    print()
    best = max(rows, key=lambda x: x[5] + x[6])
    l, r, buf, gate, strict, fb, fu, rb, ru, nh, nl = best
    print(f"most patterns: pivot {l}/{r}, gate={gate}, strictMid={strict} "
          f"-> {fb:.2f} bear / {fu:.2f} bull per 1000 bars")
    print(f"  high peaks found: {nh}, low peaks found: {nl}")
    print(f"  bearish rejections: {rb}")
    print(f"  bullish rejections: {ru}")

    zero = [x for x in rows if x[5] == 0]
    if zero:
        print("\nCONFIGURATIONS THAT DRAW NOTHING (this is the failure mode to avoid):")
        for x in zero:
            print(f"  L/R {x[0]}/{x[1]} gate={x[3]} strict={x[4]} -> 0 bearish")

    print("\nrule of thumb: below 1 pattern per 1000 bars a chart can look empty "
          "for hours and the user will call it broken.")
    return 0 if best[5] + best[6] > 0 else 1


if __name__ == "__main__":
    sys.exit(main())
