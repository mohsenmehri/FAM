#!/usr/bin/env python3
"""
compare_divergence.py — how much looser was the v3.5 divergence engine?

Both engines are the exact functions used by the Pine scripts (copied from
tools/test_divergence.py). The script sweeps a synthetic pivot/RSthe grid
(bullish side) and reports:

  * how many combinations each engine accepts,
  * how many "divergences" v3.5 found that are pure noise (price break < 0.1 ATR),
  * how many v3.5 accepted where the price structure was not a lower low at all,
  * how many of those noisy detections actually carried score weight,
  * the same numbers with "Strict: RSI must diverge too" switched OFF.

The grid is normalised to 1 ATR = 1.0 price unit, so a break of 0.05 means
"5 % of one ATR", i.e. noise.

Usage: python3 tools/compare_divergence.py
"""

import itertools
import sys

sys.path.insert(0, __file__.rsplit("/", 1)[0])
from test_divergence import div_engine, div_v35  # noqa: E402


def main():
    p2 = 99.0
    # P1 below P2 = a lower low, P1 at 99.5 = a *higher* low (structure trap)
    p1s = [99.5, 98.9, 98.0, 97.0]
    breaks = [0.001, 0.05, 0.2, 1.0]            # P3 below P1
    r2 = 30.0
    r1s = [25.0, 29.0, 34.0, 40.0]              # R1 vs R2
    r3s = [20.0, 28.0, 36.0, 50.0]              # R3 vs R1
    i1, i2, i3 = 75, 60, 90

    counts = dict(old=0, new=0, noise_old=0, noise_new=0,
                  bad_structure_old=0, bad_structure_new=0, both=0,
                  loose=0, loose_noise=0)
    total = 0

    for p1, brk, r1, r3 in itertools.product(p1s, breaks, r1s, r3s):
        total += 1
        p3 = p1 - brk
        q_old = div_v35(p3, p1, p2, r3, r1, r2, True)
        # atrv=1.0 → one ATR is one price unit here, breaks are in ATR
        ok_new, q_new, _ = div_engine(p1, p2, r1, r2, p3, r3, True,
                                      i1, i2, i3, min_price_atr=0.1, atrv=1.0)
        ok_loose, _, _ = div_engine(p1, p2, r1, r2, p3, r3, True, i1, i2, i3,
                                    min_price_atr=0.1, atrv=1.0, strict=False)
        counts["loose"] += ok_loose
        if ok_loose and brk < 0.1:
            counts["loose_noise"] += 1
        old_ok = q_old > 0.0
        counts["old"] += old_ok
        counts["new"] += ok_new
        counts["both"] += (old_ok and ok_new)
        if old_ok and brk < 0.1:
            counts["noise_old"] += 1
        if ok_new and brk < 0.1:
            counts["noise_new"] += 1
        if old_ok and p1 > p2:            # not a lower low at all
            counts["bad_structure_old"] += 1
        if ok_new and p1 > p2:
            counts["bad_structure_new"] += 1

    print(f"grid size                              : {total}")
    print(f"v3.5 accepts                           : {counts['old']}")
    print(f"v3.7 accepts (Strict)                  : {counts['new']}")
    print(f"v3.7 accepts (Strict OFF)              : {counts['loose']}")
    print(f"   …of those with break < 0.1 ATR      : {counts['loose_noise']}")
    print(f"accepted by both                       : {counts['both']}")
    print(f"v3.5 'divergences' with break < 0.1 ATR: {counts['noise_old']}")
    print(f"v3.7 'divergences' with break < 0.1 ATR: {counts['noise_new']}")
    print(f"v3.5 accepted without a lower low     : {counts['bad_structure_old']}")
    print(f"v3.7 accepted without a lower low     : {counts['bad_structure_new']}")
    ok = (counts["noise_new"] == 0 and counts["bad_structure_new"] == 0
          and counts["loose_noise"] == 0)
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
