#!/usr/bin/env python3
"""
test_chain.py — numeric tests for the v3.8 divergence-chain logic.

`chain_update()` is a 1:1 port of the chain block in
strategy/MT5_VARSI_v3.8.pine, so a failure here means the Pine logic and the
documented "triple divergence" behaviour disagree.

The key property: a chain of 3 is NOT "three signals" — every new leg must be
a *worse* price extreme than the previous leg AND a *better* RSI on the same
side, must arrive on a NEW confirmed pivot pair, and must not be older than
`Max bars between steps`. Anything else restarts the counter at 1.

Run: python3 tools/test_chain.py
"""

import sys

FAILS = []


class Chain:
    def __init__(self, maxgap=40, atr=1.0):
        self.maxgap = maxgap
        self.n = 0
        self.last_ix = None      # frozen pivot index of the last counted leg
        self.last_bar = None
        self.last_px = None      # price extreme of the last counted leg
        self.last_rsi = None
        self.points = []         # (x, y) of the counted legs, max 3

    def update(self, div_ok, pivot_ix, bar, px, rsi, bull=True, confirmed=True):
        """Mirror of the Pine block (bull side; bear is the exact mirror)."""
        if not confirmed or not div_ok:
            return self.n
        if pivot_ix == self.last_ix:          # same pair → can never add a leg
            return self.n
        if px is None or rsi is None:
            return self.n
        if bull:
            cont = (self.last_px is not None and self.last_rsi is not None
                    and self.last_bar is not None
                    and (bar - self.last_bar) <= self.maxgap
                    and px < self.last_px and rsi > self.last_rsi)
        else:
            cont = (self.last_px is not None and self.last_rsi is not None
                    and self.last_bar is not None
                    and (bar - self.last_bar) <= self.maxgap
                    and px > self.last_px and rsi < self.last_rsi)
        self.n = self.n + 1 if cont else 1
        self.last_ix, self.last_bar, self.last_px, self.last_rsi = pivot_ix, bar, px, rsi
        if not cont:
            self.points = []
        self.points.append((bar, px))
        self.points = self.points[-3:]
        return self.n


def check(name, cond, detail=""):
    if cond:
        print(f"  PASS  {name}")
    else:
        FAILS.append(name)
        print(f"  FAIL  {name}   {detail}")


def main():
    print("1) a real triple bullish divergence → chain = 3")
    c = Chain()
    c.update(True, 10, 50, 100.0, 28.0)     # leg 1: low 100.0, RSI 28
    c.update(True, 20, 90, 99.0, 31.0)      # leg 2: LOWER low, HIGHER RSI
    n = c.update(True, 30, 130, 98.0, 35.0)  # leg 3: again lower low, higher RSI
    check("chain counted 3 legs", n == 3, n)
    check("3 points kept for drawing", len(c.points) == 3, c.points)

    print("2) same pivot pair repeated → never counts twice (anti-repaint)")
    c2 = Chain()
    c2.update(True, 10, 50, 100.0, 28.0)
    for bar in (51, 52, 60, 70):
        c2.update(True, 10, bar, 100.0, 28.0)   # identical pair, bar keeps moving
    check("still 1 leg (same ib1)", c2.n == 1, c2.n)

    print("3) lower low but LOWER RSI is not a divergence → restart at 1")
    c3 = Chain()
    c3.update(True, 10, 50, 100.0, 28.0)
    c3.update(True, 20, 90, 99.0, 31.0)
    n = c3.update(True, 30, 130, 98.0, 25.0)    # RSI fell with price
    check("chain restarted", n == 1, n)
    check("drawing buffer cleared", c3.points == [(130, 98.0)], c3.points)

    print("4) higher low with higher RSI is not a NEW low → restart at 1")
    c4 = Chain()
    c4.update(True, 10, 50, 100.0, 28.0)
    n = c4.update(True, 20, 90, 101.0, 33.0)
    check("chain restarted (no lower low)", n == 1, n)

    print("5) gap larger than 'Max bars between steps' → restart at 1")
    c5 = Chain(maxgap=40)
    c5.update(True, 10, 50, 100.0, 28.0)
    n = c5.update(True, 20, 50 + 41, 99.0, 31.0)
    check("chain restarted after the gap", n == 1, n)
    c6 = Chain(maxgap=40)
    c6.update(True, 10, 50, 100.0, 28.0)
    n = c6.update(True, 20, 50 + 40, 99.0, 31.0)
    check("exactly at the limit still counts", n == 2, n)

    print("6) bear side is the mirror (higher high + lower RSI = continuation)")
    cb = Chain()
    cb.update(True, 10, 50, 100.0, 72.0, bull=False)
    cb.update(True, 20, 90, 101.0, 68.0, bull=False)
    n = cb.update(True, 30, 130, 102.0, 63.0, bull=False)
    check("bearish chain = 3", n == 3, n)

    print("7) anti-repaint: unconfirmed bars never touch the chain")
    c7 = Chain()
    c7.update(True, 10, 50, 100.0, 28.0)
    c7.update(True, 20, 90, 99.0, 31.0, confirmed=False)
    check("live bar ignored", c7.n == 1, c7.n)

    print("8) no divergence → nothing happens at all")
    c8 = Chain()
    c8.update(False, 10, 50, 100.0, 28.0)
    check("chain stays 0", c8.n == 0, c8.n)

    print("9) only the last 3 legs are kept (drawing budget)")
    c9 = Chain(maxgap=999)
    px, rsi = 100.0, 20.0
    for k in range(6):
        c9.update(True, 10 * (k + 1), 50 + 40 * k, px, rsi)
        px, rsi = px - 1.0, rsi + 3.0
    check("6 legs counted", c9.n == 6, c9.n)
    check("buffer capped at 3", len(c9.points) == 3, c9.points)

    print()
    if FAILS:
        print(f"{len(FAILS)} FAILED: {FAILS}")
        return 1
    print("all chain tests passed")
    return 0


if __name__ == "__main__":
    sys.exit(main())
