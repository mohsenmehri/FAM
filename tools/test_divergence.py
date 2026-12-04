#!/usr/bin/env python3
"""
test_divergence.py — numeric tests for the v3.7 divergence engine.

`div_engine()` below is a 1:1 copy of `f_div_engine()` in
strategy/MT5_VARSI_v3.7.pine (same order of operations, same na/ordering
guards), so a failure here means the Pine code and the documented behaviour
disagree. `div_v35()` is the old engine, kept only to prove that the cases the
new one rejects really were accepted before.

Run: python3 tools/test_divergence.py
"""

import sys

FAILS = []
# Prices in the fixtures are forex-like (~1.0900) so one ATR is 0.01 price
# units: a 0.005 move is half an ATR, a 0.0001 move is one tick = 0.01 ATR.
ATR = 0.01


def n_lift(x, mn):
    if x < mn:
        return 0.0
    return 1.0 if x >= 18 else 0.7 if x >= 12 else 0.4


def div_v35(p3, p1, p2, r3, r1, r2, is_bull, min_lift=5.0):
    """v3.5: price side compares P3 vs P1, RSI side compares R1 vs R2."""
    if is_bull:
        p_ll = p1 is not None and p3 < p1
        p_ll2 = p2 is not None and p1 < p2
        r_hl = r1 is not None and r2 is not None and r3 > r1 and r1 > r2
        price_div = 1.0 if p_ll else 0.0
        bonus = 0.2 if (p_ll and p_ll2) else 0.0
        rsi_div = n_lift(r3 - r1, min_lift) if r_hl else 0.0
    else:
        p_hh = p1 is not None and p3 > p1
        p_hh2 = p2 is not None and p1 > p2
        r_lh = r1 is not None and r2 is not None and r3 < r1 and r1 < r2
        price_div = 1.0 if p_hh else 0.0
        bonus = 0.2 if (p_hh and p_hh2) else 0.0
        rsi_div = n_lift(r1 - r3, min_lift) if r_lh else 0.0
    return min(1.0, (price_div + rsi_div) / 2.0 + bonus)


def div_engine(p1, p2, r1, r2, p3, r3, is_bull, i1, i2, i3, *,
               min_lift=5.0, min_rsi_delta=0.0, min_price_atr=0.0,
               strict=True, pivot_min_gap=3, max_age=30,
               hidden=False, hidden_factor=0.6,
               bar=None, confirmed=True, atrv=ATR):
    # the engine runs on the bar that carries P3, so "now" is P3 unless given
    bar = i3 if bar is None else bar
    have = (confirmed
            and None not in (p1, p2, p3, r1, r2, r3, i1, i2, i3)
            and i1 != i2 and i1 > i2 and i3 > i1
            and (i1 - i2) >= pivot_min_gap
            and (max_age <= 0 or (bar - i2) <= max_age))
    q, kind = 0.0, 0
    if have and atrv > 0:
        brk = (p1 - p3) if is_bull else (p3 - p1)
        pen = brk / atrv
        reg_price = (p1 < p2) if is_bull else (p1 > p2)
        reg_rsi = (r1 > r2) if is_bull else (r1 < r2)
        rsi_delta = (r3 - r1) if is_bull else (r1 - r3)
        rsi_ok = rsi_delta >= min_lift and rsi_delta >= min_rsi_delta
        if not strict:
            reg_price = True
            reg_rsi = True
        if reg_price and reg_rsi and brk > 0.0 and pen >= min_price_atr and rsi_ok:
            price_str = min(1.0, pen / max(min_price_atr, 0.01))
            rsi_str = n_lift(rsi_delta, min_lift)
            depth = 1.0 if pen >= 1.5 else 0.6 if pen >= 0.3 else 0.3
            q = 0.60 * price_str + 0.40 * rsi_str + 0.10 * depth
            kind = 1
        elif hidden:
            hid_price = (p1 > p2) if is_bull else (p1 < p2)
            hid_rsi = (r1 < r2) if is_bull else (r1 > r2)
            sep = abs(p1 - p2) / atrv
            dlt = abs(r1 - r2)
            if (hid_price and hid_rsi and sep >= min_price_atr
                    and dlt >= min_lift):
                p_str = min(1.0, sep / max(min_price_atr, 0.01))
                q = hidden_factor * (0.5 * p_str + 0.5 * n_lift(dlt, min_lift))
                kind = 2
    q = min(1.0, max(0.0, q))
    return (kind != 0 and q > 0.0), q, kind


def check(name, cond, detail=""):
    if cond:
        print(f"  PASS  {name}")
    else:
        FAILS.append(name)
        print(f"  FAIL  {name}   {detail}")


def main():
    i2, i1, i3 = 60, 75, 90          # P2 oldest, P1 middle, P3 the breaking bar

    print("1) classic BULLISH regular divergence (lower low, higher RSI low)")
    ok, q, kind = div_engine(1.0900, 1.0950, 32.0, 26.0, 1.0800, 38.0, True,
                             i1, i2, i3, min_price_atr=0.1)
    check("detected", ok, (ok, q, kind))
    check("classified regular (kind 1)", kind == 1, kind)
    check("quality in (0, 1]", 0.0 < q <= 1.0, q)

    print("2) BEARISH mirror (higher high, lower RSI high)")
    ok2, q2, kind2 = div_engine(1.1100, 1.1050, 68.0, 74.0, 1.1200, 62.0, False,
                                i1, i2, i3, min_price_atr=0.1)
    check("detected", ok2, (ok2, q2, kind2))
    check("classified regular", kind2 == 1, kind2)
    check("exact mirror symmetry of the score", abs(q - q2) < 1e-12, (q, q2))

    print("3) REGRESSION — a 1-tick penetration is not a divergence")
    tick = 0.0001
    check("v3.5 scored the noise",
          div_v35(1.0900, 1.0950, 30.0, 22.0, 1.0900 - tick, 40.0, True) > 0.0)
    check("v3.7 rejects it (break < Min price break)",
          div_engine(1.0900, 1.0950, 30.0, 22.0, 1.0900 - tick, 40.0, True,
                     i1, i2, i3, min_price_atr=0.1)[0] is False)
    check("a 0.15 ATR break is accepted",
          div_engine(1.0900, 1.0950, 30.0, 22.0, 1.0900 - 0.0015, 40.0, True,
                     i1, i2, i3, min_price_atr=0.1)[0] is True,
          div_engine(1.0900, 1.0950, 30.0, 22.0, 1.0900 - 0.0015, 40.0, True,
                     i1, i2, i3, min_price_atr=0.1))

    print("4) the price side is anchored on the pivot pair (v3.5 anchored on P3)")
    # v3.5: price half asks p3 < p1 only, so ANY sweep under the last pivot
    # counts, even when P1 itself sits ABOVE P2 (no lower low in the structure).
    # Here P1 > P2, so there is no lower low:  the classic "sweep of an old low,
    # price structure still making higher lows" trap.
    old = div_v35(p3=1.0850, p1=1.0900, p2=1.0800, r3=45.0, r1=30.0, r2=25.0,
                  is_bull=True)
    check("v3.5 scores that sweep 0.85", abs(old - 0.85) < 1e-12, old)
    check("v3.7 rejects it: P1 above P2 is not a lower low",
          div_engine(1.0900, 1.0800, 30.0, 25.0, 1.0850, 45.0, True,
                     i1, i2, i3, min_price_atr=0.1)[0] is False)

    print("4b) 'Strict' is a real switch (off = thresholds only)")
    trap = dict(p1=1.0900, p2=1.0800, r1=30.0, r2=25.0, p3=1.0850, r3=45.0,
                is_bull=True, i1=i1, i2=i2, i3=i3, min_price_atr=0.1)
    check("stricter structure ON rejects the sweep of an old low",
          div_engine(**trap) [0] is False)
    check("structure OFF accepts it, thresholds still applied",
          div_engine(**{**trap, "strict": False})[0] is True)
    noise = dict(p1=1.0900, p2=1.0800, r1=30.0, r2=25.0, p3=1.0900 - 0.0001,
                 r3=45.0, is_bull=True, i1=i1, i2=i2, i3=i3, min_price_atr=0.1,
                 strict=False)
    check("…but a 1-tick break is still rejected with Strict off",
          div_engine(**noise)[0] is False)

    print("5) RSI must really improve (min lift / extra delta)")
    weak = div_engine(1.0900, 1.0950, 30.0, 25.0, 1.0850, 33.0, True,
                      i1, i2, i3, min_price_atr=0.1)          # +3 RSI
    strong = div_engine(1.0900, 1.0950, 30.0, 25.0, 1.0800, 45.0, True,
                        i1, i2, i3, min_price_atr=0.1)        # +15 RSI
    strict_delta = div_engine(1.0900, 1.0950, 30.0, 25.0, 1.0800, 40.0, True,
                              i1, i2, i3, min_price_atr=0.1, min_rsi_delta=15.0)
    check("+3 RSI is below the lift threshold → rejected", weak[0] is False, weak)
    check("+15 RSI is accepted", strong[0] is True, strong)
    check("Min RSI delta raises the bar (+10 rejected at 15)", strict_delta[0] is False)

    print("6) HIDDEN (continuation) divergence — measured on the pivot pair")
    hidden_args = dict(p1=1.0950, p2=1.0900, r1=30.0, r2=40.0, p3=1.1000,
                       r3=35.0, is_bull=True, i1=i1, i2=i2, i3=i3,
                       min_price_atr=0.05, hidden=True)
    check("off by default", div_engine(**{**hidden_args, "hidden": False})[0] is False)
    okh, qh, kh = div_engine(**{**hidden_args, "hidden": True, "hidden_factor": 0.6})
    check("enabled → detected as hidden (kind 2)", okh and kh == 2, (okh, kh))
    check("hidden score <= hidden factor (discounted)", 0.0 < qh <= 0.6, qh)
    both = div_engine(1.0900, 1.0950, 32.0, 26.0, 1.0800, 38.0, True, i1, i2, i3,
                      min_price_atr=0.1, hidden=True)
    check("a regular pattern keeps kind 1 even when hidden is enabled",
          both[2] == 1, both)

    print("7) structure guards")
    check("pivots closer than 'Min bars between pivots' → rejected",
          div_engine(1.09, 1.095, 30, 25, 1.085, 40, True, i1=20, i2=19, i3=90,
                     min_price_atr=0.0)[0] is False)
    check("reference pivot older than 'Max pivot age' → rejected",
          div_engine(1.09, 1.095, 30, 25, 1.085, 40, True, i1=30, i2=10, i3=90,
                     min_price_atr=0.0, max_age=30)[0] is False)
    check("P3 earlier than P1 (impossible ordering) → rejected",
          div_engine(1.09, 1.095, 30, 25, 1.085, 40, True, i1=95, i2=75, i3=90,
                     min_price_atr=0.0)[0] is False)
    check("missing pivot data (na) → rejected",
          div_engine(1.09, None, 30, 25, 1.085, 40, True, i1, i2, i3)[0] is False)

    print("8) ANTI-REPAINT: an unconfirmed bar can never produce a divergence")
    ok, q, kind = div_engine(1.09, 1.095, 30, 25, 1.085, 40, True, i1, i2, i3,
                             min_price_atr=0.0, confirmed=False)
    check("live bar → clean slate", (ok, q, kind) == (False, 0.0, 0), (ok, q, kind))

    print("9) monotonicity — stricter thresholds never accept more")
    loose = div_engine(1.0900, 1.0950, 30.0, 25.0, 1.0888, 40.0, True, i1, i2, i3,
                       min_price_atr=0.05)     # 0.12 ATR break
    tight = div_engine(1.0900, 1.0950, 30.0, 25.0, 1.0888, 40.0, True, i1, i2, i3,
                       min_price_atr=0.25)
    check("0.12 ATR break passes the loose threshold", loose[0] is True)
    check("…and fails the strict one", tight[0] is False)
    q_small = div_engine(1.09, 1.10, 30, 25, 1.0866, 33, True, i1, i2, i3,
                         min_price_atr=0.05)[1]      # ~0.34 ATR, +3 RSI
    q_big = div_engine(1.09, 1.10, 30, 25, 1.0700, 50, True, i1, i2, i3,
                       min_price_atr=0.05)[1]        # 2 ATR, +20 RSI
    check("deeper break + bigger RSI delta scores higher", q_big > q_small,
          (q_small, q_big))
    check("score never leaves [0, 1]",
          all(0.0 <= q <= 1.0 for q in (
              div_engine(1.09, 1.10, 30, 25, 0.50, 99, True, i1, i2, i3)[1],
              div_engine(1.09, 1.10, 30, 25, 1.0899, 30.0001, True, i1, i2, i3)[1])))

    print()
    if FAILS:
        print(f"{len(FAILS)} FAILED: {FAILS}")
        return 1
    print("all divergence tests passed")
    return 0


if __name__ == "__main__":
    sys.exit(main())
