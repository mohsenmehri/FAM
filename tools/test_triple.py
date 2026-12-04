#!/usr/bin/env python3
"""
test_triple.py — numeric tests for the v3.9 classic triple divergence.

`tdiv()` below is a 1:1 port of `f_tdiv()` in strategy/MT5_VARSI_v3.9.pine.

The pattern the user asked for (bearish):
    three CONSECUTIVE peaks, price makes a HIGHER high each time, while the RSI
    makes a LOWER high each time. No other pivot in between.

"Consecutive" is guaranteed by construction: the pivot ring buffer only holds
the last three confirmed pivots, so any pivot between the three would itself be
one of them. These tests focus on the numeric side: how much each leg must move
and what is rejected as noise.

Prices are forex-like, so 1 ATR = 0.01 price units.

Run: python3 tools/test_triple.py
"""

import sys

FAILS = []
ATR = 0.01


def tdiv(p1, p2, p3, r1, r2, r3, i1, i2, i3, is_bull, *,
         mode="Regular", min_prc=0.15, min_rsi=2.0, min_leg=4, max_leg=60,
         max_span=120, use=True, confirmed=True, atrv=ATR):
    have = (use and confirmed and atrv > 0
            and None not in (p1, p2, p3, r1, r2, r3, i1, i2, i3)
            and i1 < i2 < i3)
    q, kind = 0.0, 0
    if have:
        step_p = min_prc * atrv
        leg1, leg2 = i2 - i1, i3 - i2
        geom = (min_leg <= leg1 <= max_leg and min_leg <= leg2 <= max_leg
                and (i3 - i1) <= max_span)
        if geom:
            dp21 = (p1 - p2) if is_bull else (p2 - p1)
            dp32 = (p2 - p3) if is_bull else (p3 - p2)
            dr21 = (r2 - r1) if is_bull else (r1 - r2)
            dr32 = (r3 - r2) if is_bull else (r2 - r3)
            pr_reg = dp21 >= step_p and dp32 >= step_p
            rs_reg = dr21 >= min_rsi and dr32 >= min_rsi
            pr_hid = -dp21 >= step_p and -dp32 >= step_p
            rs_hid = -dr21 >= min_rsi and -dr32 >= min_rsi
            if mode in ("Regular", "Both") and pr_reg and rs_reg:
                kind = 1
            elif mode in ("Hidden", "Both") and pr_hid and rs_hid:
                kind = 2
            if kind != 0:
                p_str = min(1.0, min(dp21, dp32) / step_p) if step_p > 0 else 1.0
                r_str = min(1.0, min(dr21, dr32) / min_rsi) if min_rsi > 0 else 1.0
                q = 0.5 * p_str + 0.5 * r_str
                if kind == 2:
                    q *= 0.7
                q = min(1.0, max(0.0, q))
    return (kind != 0), q, kind


def check(name, cond, detail=""):
    if cond:
        print(f"  PASS  {name}")
    else:
        FAILS.append(name)
        print(f"  FAIL  {name}   {detail}")


def main():
    i1, i2, i3 = 60, 75, 90          # three consecutive pivots

    print("1) BEARISH triple: price higher highs, RSI lower highs")
    ok, q, k = tdiv(1.0900, 1.0950, 1.1000,     # higher high each time
                    72.0, 68.0, 64.0,           # lower RSI high each time
                    i1, i2, i3, False)
    check("detected", ok, (ok, q, k))
    check("classified regular", k == 1, k)
    check("quality in (0,1]", 0.0 < q <= 1.0, q)

    print("2) BULLISH mirror: price lower lows, RSI higher lows")
    ok, q, k = tdiv(1.1000, 1.0950, 1.0900,
                    28.0, 32.0, 36.0,
                    i1, i2, i3, True)
    check("detected", ok, (ok, q, k))
    check("regular", k == 1, k)

    print("3) EXACT mirror symmetry of the score")
    okb, qb, kb = tdiv(1.0900, 1.0950, 1.1000, 72.0, 68.0, 64.0, i1, i2, i3, False)
    okr, qr, kr = tdiv(1.1000, 1.0950, 1.0900, 28.0, 32.0, 36.0, i1, i2, i3, True)
    check("bull == bear score", abs(qb - qr) < 1e-12, (qb, qr))

    print("4) REGRESSION: three peaks that are all EQUAL are not a divergence")
    ok, _, _ = tdiv(1.0900, 1.0900, 1.0900, 70.0, 70.0, 70.0, i1, i2, i3, False)
    check("flat peaks rejected", ok is False)

    print("5) REGRESSION: peaks that break the pattern")
    ok, _, _ = tdiv(1.0900, 1.0950, 1.1000, 64.0, 68.0, 72.0, i1, i2, i3, False)
    check("price HH but RSI also HH → no divergence", ok is False)
    ok, _, _ = tdiv(1.1000, 1.0950, 1.0900, 72.0, 68.0, 64.0, i1, i2, i3, False)
    check("price lower highs on a bear side → no divergence", ok is False)

    print("6) a tiny second leg is noise, not a peak")
    ok, _, _ = tdiv(1.0900, 1.0950, 1.09505, 72.0, 68.0, 64.0, i1, i2, i3, False,
                    min_prc=0.15)
    check("0.005 price step (< 0.15 ATR) rejected", ok is False, 0.005 / ATR)
    ok, _, _ = tdiv(1.0900, 1.0950, 1.09502, 72.0, 68.0, 63.9, i1, i2, i3, False,
                    min_prc=0.15, min_rsi=2.0)
    check("…and so is a 0.1 RSI step", ok is False)

    print("7) legs must be spaced and inside the window")
    ok, _, _ = tdiv(1.0900, 1.0950, 1.1000, 72.0, 68.0, 64.0, 60, 62, 90, False,
                    min_leg=4)
    check("2 bars between peaks 1-2 → rejected", ok is False)
    ok, _, _ = tdiv(1.0900, 1.0950, 1.1000, 72.0, 68.0, 64.0, 10, 77, 90, False,
                    max_leg=60)
    check("67 bars between peaks 1-2 → rejected", ok is False)
    ok, _, _ = tdiv(1.0900, 1.0950, 1.1000, 72.0, 68.0, 64.0, 10, 60, 140, False,
                    max_span=120)
    check("130-bar total span → rejected", ok is False)

    print("8) HIDDEN mode: price lower highs but RSI higher highs")
    args = dict(p1=1.1000, p2=1.0950, p3=1.0900, r1=64.0, r2=68.0, r3=72.0,
                i1=i1, i2=i2, i3=i3, is_bull=False)
    check("off in Regular mode", tdiv(**args, mode="Regular")[0] is False)
    okh, qh, kh = tdiv(**args, mode="Hidden")
    check("detected in Hidden mode", okh and kh == 2, (okh, kh))
    check("hidden score is discounted", qh < 1.0, qh)
    okb, _, kb = tdiv(1.0900, 1.0950, 1.1000, 72.0, 68.0, 64.0, i1, i2, i3, False,
                      mode="Both")
    check("Both mode still returns the regular one first", okb and kb == 1, kb)

    print("9) anti-repaint")
    ok, q, k = tdiv(1.0900, 1.0950, 1.1000, 72.0, 68.0, 64.0, i1, i2, i3, False,
                    confirmed=False)
    check("unconfirmed bar can never produce a triple", (ok, q, k) == (False, 0.0, 0))

    print("10) monotonicity of the thresholds")
    loose = tdiv(1.0900, 1.0950, 1.0960, 72.0, 68.0, 66.0, i1, i2, i3, False,
                 min_prc=0.05, min_rsi=1.0)
    tight = tdiv(1.0900, 1.0950, 1.0960, 72.0, 68.0, 66.0, i1, i2, i3, False,
                 min_prc=0.5, min_rsi=5.0)
    check("loose thresholds accept", loose[0] is True, loose)
    check("tight thresholds reject", tight[0] is False, tight)
    qs = tdiv(1.0900, 1.0950, 1.0960, 72.0, 70.0, 68.0, i1, i2, i3, False)[1]
    qb_ = tdiv(1.0900, 1.0950, 1.1200, 72.0, 60.0, 45.0, i1, i2, i3, False)[1]
    check("bigger moves score higher", qb_ > qs, (qs, qb_))

    print("11) the switch really switches it off")
    ok, q, k = tdiv(1.0900, 1.0950, 1.1000, 72.0, 68.0, 64.0, i1, i2, i3, False,
                    use=False)
    check("use=False → nothing", (ok, q, k) == (False, 0.0, 0))

    print()
    if FAILS:
        print(f"{len(FAILS)} FAILED: {FAILS}")
        return 1
    print("all triple-divergence tests passed")
    return 0


if __name__ == "__main__":
    sys.exit(main())
