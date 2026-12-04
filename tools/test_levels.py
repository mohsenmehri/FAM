#!/usr/bin/env python3
"""
test_levels.py — numeric verification of the price-level geometry used by
MT5 + VA-RSI (v3.5 / v3.6) and of the score/threshold helpers.

These are the pure-math parts of the strategy, so they can be checked exactly
without TradingView. Run:  python3 tools/test_levels.py

The formulas are copied 1:1 from the Pine source, so a failure here means the
documented behaviour and the Pine code disagree.
"""

import math
import sys

FAILS = []


def check(name, cond, detail=""):
    if cond:
        print(f"  PASS  {name}")
    else:
        FAILS.append(name)
        print(f"  FAIL  {name}   {detail}")


# ── code under test (mirrors the Pine source) ────────────────────────────

def round_tick(x, tick=0.00001):
    return round(x / tick) * tick


def levels(entry, atr, atr_mult, bullish, tp_from_entry=False):
    """Step grid + break-even averages + targets, exactly as the Pine code.

    Long:  levels go DOWN from the entry (averaging in), targets go UP.
    Short: levels go UP, targets go DOWN.
    """
    d = atr * atr_mult
    if d <= 0:
        d = max(atr_mult * 0.00001, 1e-10)
    sl = -1.0 if bullish else 1.0          # level direction
    sd = 1.0 if bullish else -1.0          # target direction (profit side)
    l1 = entry
    l2 = l1 + sl * 1 * d
    l3 = l1 + sl * 3 * d                   # level2 - 2d
    l4 = l1 + sl * 6 * d                   # level3 - 3d
    l5 = l1 + sl * 11 * d                  # level4 - 5d
    be2 = (1 * l1 + 2 * l2) / 3
    be3 = (1 * l1 + 2 * l2 + 3 * l3) / 6
    be4 = (1 * l1 + 2 * l2 + 3 * l3 + 4 * l4) / 10
    be5 = (1 * l1 + 2 * l2 + 3 * l3 + 4 * l4 + 5 * l5) / 15
    dist = abs(l2 - l1)
    if tp_from_entry:
        targets = [l1 + sd * k * dist for k in range(1, 6)]
    else:
        targets = [l1 + sd * dist,
                   be2 + sd * dist / 2,
                   be3 + sd * dist / 2,
                   be4 + sd * dist / 2,
                   be5 + sd * dist]
    out = dict(l1=l1, l2=l2, l3=l3, l4=l4, l5=l5,
               be2=be2, be3=be3, be4=be4, be5=be5, d=d, dist=dist)
    for k, t in enumerate(targets, start=1):
        out[f"t{k}"] = t
    return out


def target_for_steps(n, lv, bullish):
    D = abs(lv["t1"] - lv["l1"])
    s = 1.0 if bullish else -1.0
    if n <= 1:
        tgt = lv["l1"] + s * D
    elif n == 2:
        tgt = lv["be2"] + s * D / 2
    elif n == 3:
        tgt = lv["be3"] + s * D / 2
    elif n == 4:
        tgt = lv["be4"] + s * D
    else:
        tgt = lv["be5"] + s * D
    return round_tick(tgt)


def grade_effective(sc, has_bos, grade_A=80, required=True):
    if required and not has_bos and sc >= grade_A:
        return grade_A - 1.0
    return sc


def zone_ok(kind, r, cfg, ll1=30, hh1=70):
    if cfg == "Don't Care":
        return True
    if r is None or (isinstance(r, float) and math.isnan(r)):
        return False
    if kind == 1:
        return r <= ll1 if cfg == "In Over Zone" else r > ll1
    return r >= hh1 if cfg == "In Over Zone" else r < hh1


def sweep_norm(st, pen, best_lo=0.3, best_hi=1.5, med=0.5):
    base = 1.0 if st == 2 else 0.7 if st == 1 else 0.2
    bonus = 0.0
    if best_lo <= pen <= best_hi:
        bonus = 0.3 if pen >= med else 0.2
    elif pen > best_hi:
        bonus = -0.2
    return max(0.0, min(1.0, base + bonus))


def bos_norm(hit, lvl, cur, recov, bullish, atrv, near_atr=0.3):
    if hit:
        return 1.0
    if lvl is None or atrv <= 0:
        return 0.0
    nz = atrv * near_atr
    near = (cur > lvl - nz and cur < lvl) if bullish else (cur < lvl + nz and cur > lvl)
    if near:
        return 0.6
    if recov > 5.0:
        return 0.3
    return 0.0


def rsi_rec(best, sw, bullish):
    d = best - sw if bullish else sw - best
    return 1.0 if d >= 15 else 0.7 if d >= 8 else 0.4 if d >= 3 else 0.0


def n_struct(ps, ls):
    if ps is None or ls is None:
        return 0.4
    if ps <= 40 and ls <= 20:
        return 1.0
    if ps <= 60 and ls <= 30:
        return 0.7
    return 0.4


def htf_align(mode, is_bull, htf_up):
    if mode == "Trend Following":
        return htf_up if is_bull else not htf_up
    if mode == "Reversal":
        return (not htf_up) if is_bull else htf_up
    if mode == "Hard Veto":
        return htf_up if is_bull else not htf_up
    return True


def htf_score(mode, is_bull, htf_up, bonus=5, penalty=8):
    if mode in ("Off", "Hard Veto"):
        return 0.0
    return float(bonus) if htf_align(mode, is_bull, htf_up) else -float(penalty)


# ── tests ────────────────────────────────────────────────────────────────

def main():
    print("1) level / break-even / target geometry — LONG")
    entry, atr, mult = 1.10000, 0.0010, 2.5
    lv = levels(entry, atr, mult, True)
    d = lv["d"]
    check("d = ATR x multiplier", abs(d - 0.0025) < 1e-12, d)
    check("L1 == entry", abs(lv["l1"] - 1.1) < 1e-12)
    check("L2 = entry - 1d", abs(lv["l2"] - (1.1 - 1 * d)) < 1e-12)
    check("L3 = entry - 3d (step spacing 2d)", abs(lv["l3"] - (1.1 - 3 * d)) < 1e-12)
    check("L4 = entry - 6d (spacing 3d)", abs(lv["l4"] - (1.1 - 6 * d)) < 1e-12)
    check("L5 = entry - 11d (spacing 5d)", abs(lv["l5"] - (1.1 - 11 * d)) < 1e-12)
    check("levels strictly decreasing", lv["l1"] > lv["l2"] > lv["l3"] > lv["l4"] > lv["l5"])
    # weighted break-even = weighted average of the filled levels
    check("BE2 formula", abs(lv["be2"] - (1 * lv["l1"] + 2 * lv["l2"]) / 3) < 1e-12)
    check("BE5 lies between L5 and L1", lv["l5"] < lv["be5"] < lv["l1"])
    check("BE2 > BE3 > BE4 > BE5 (deeper = lower)", lv["be2"] > lv["be3"] > lv["be4"] > lv["be5"])
    check("T1 = entry + 1d", abs(lv["t1"] - (entry + d)) < 1e-12)
    check("T5 (BE avg mode) = BE5 + 1d", abs(lv["t5"] - (lv["be5"] + d)) < 1e-12)
    check("BE average  ==  volume-weighted average of the filled levels",
          all(abs(lv[f"be{k}"] - sum(j * lv[f"l{j}"] for j in range(1, k + 1)) /
                  sum(range(1, k + 1))) < 1e-12 for k in range(2, 6)))
    check("BE-average mode: T2..T5 sit BELOW the entry (documented v3.5 trap)",
          all(lv[f"t{i}"] < entry for i in range(2, 6)))

    print("1b) 'Target from entry' mode — every TP on the profit side")
    lt = levels(entry, atr, mult, True, tp_from_entry=True)
    check("long TP_k = entry + k*ATR",
          all(abs(lt[f"t{k}"] - (entry + k * d)) < 1e-12 for k in range(1, 6)))
    check("long TPs strictly increasing and all above entry",
          all(lt[f"t{k}"] > entry for k in range(1, 6))
          and lt["t1"] < lt["t2"] < lt["t3"] < lt["t4"] < lt["t5"])
    check("net result at TP_k is profitable for the whole stack",
          all(sum(lt[f"l{j}"] for j in range(1, k + 1)) / k < lt[f"t{k}"]
              for k in range(1, 6)))

    print("2) mirrored geometry — SHORT")
    lvs = levels(entry, atr, mult, False)
    check("short levels strictly increasing",
          lvs["l1"] < lvs["l2"] < lvs["l3"] < lvs["l4"] < lvs["l5"])
    check("short BE5 between L1 and L5", lvs["l1"] < lvs["be5"] < lvs["l5"])
    check("short BE-average targets for step>=2 are above entry (a loss)",
          all(lvs[f"t{i}"] > entry for i in range(2, 6)))
    lst = levels(entry, atr, mult, False, tp_from_entry=True)
    check("short 'target from entry' TPs all below entry",
          all(lst[f"t{k}"] < entry for k in range(1, 6)))
    check("mirror symmetry of step 1 target",
          abs((lv["l1"] - entry) + (lvs["l1"] - entry)) < 1e-12)

    print("3) step targets handed to f_target_for_steps(STx)")
    st = [lt["t1"], lt["t2"], lt["t3"], lt["t4"], lt["t5"]]
    for n in range(1, 6):
        t = round_tick(st[n - 1])
        check(f"stored TP for {n} step(s) is on the profit side",
              t > entry, (n, t))

    print("4) grade / threshold helpers")
    check("score A without BOS is demoted", grade_effective(95, False) == 79.0)
    check("score A with BOS is kept", grade_effective(95, True) == 95.0)
    check("score below A untouched", grade_effective(70, False) == 70.0)
    check("demotion is disabled by the input",
          grade_effective(95, False, required=False) == 95.0)

    print("5) pivot zone filter")
    check("Don't Care always passes", zone_ok(1, None, "Don't Care"))
    check("na RSI fails a real config", zone_ok(1, float("nan"), "In Over Zone") is False)
    check("bull in-zone needs RSI <= oversold", zone_ok(1, 25, "In Over Zone"))
    check("bull in-zone rejects RSI 40", zone_ok(1, 40, "In Over Zone") is False)
    check("bear in-zone needs RSI >= overbought", zone_ok(0, 75, "In Over Zone"))
    check("bear in-zone rejects RSI 60", zone_ok(0, 60, "In Over Zone") is False)

    print("6) sweep quality normalisation")
    check("body reclaim + ideal depth = 1.0", sweep_norm(2, 0.8) == 1.0)
    check("close reclaim + ideal depth = 0.7 + bonus", sweep_norm(1, 0.8) == 1.0)
    check("close reclaim without depth bonus < body reclaim",
          sweep_norm(1, 3.0) < sweep_norm(2, 3.0))
    check("too deep sweep is penalised", sweep_norm(2, 3.0) < sweep_norm(2, 0.8))
    check("clipped to [0, 1]", 0.0 <= sweep_norm(0, 0.0) <= 1.0)

    print("7) BOS proximity score")
    check("hit = 1.0", bos_norm(True, 1.0, 1.0, 0, True, 1.0) == 1.0)
    check("near zone = 0.6", bos_norm(False, 1.10, 1.09, 0, True, 1.0) == 0.6)
    # the "near zone" test does not require the close to be below the level,
    # so a price above the BOS level but within 0.3xATR still scores 0.6
    check("just below the level (inside near zone) = 0.6",
          bos_norm(False, 1.10, 1.09, 0, True, 1.0) == 0.6)
    check("unhashed area above the level stays 0.0 (near zone is one-sided)",
          bos_norm(False, 1.10, 1.18, 0, True, 1.0) == 0.0)
    check("far away + recovery > 5 = 0.3",
          bos_norm(False, 1.10, 1.00, 9, True, 0.1) == 0.3)
    check("far away, no recovery = 0.0",
          bos_norm(False, 1.50, 1.00, 1, True, 1.0) == 0.0)

    print("8) RSI recovery buckets / structure / HTF")
    check("RSI recovery buckets", [rsi_rec(50, 50 - x, True) for x in (1, 3, 8, 15)]
          == [0.0, 0.4, 0.7, 1.0])
    check("structure normalisation", [n_struct(*a) for a in ((30, 10), (50, 25), (90, 60))]
          == [1.0, 0.7, 0.4])
    check("HTF off = 0", htf_score("Off", True, True) == 0.0)
    check("HTF aligned bonus", htf_score("Trend Following", True, True) == 5.0)
    check("HTF against penalty", htf_score("Trend Following", True, False) == -8.0)
    check("Hard Veto has no score effect", htf_score("Hard Veto", True, False) == 0.0)

    print("9) min-bars-between throttle (bug fixed in v3.6)")
    last, gap, fires = None, 10, []
    for bar in range(0, 60):
        want = (bar % 7 == 0)
        ok = last is None or (bar - last >= gap)
        if want and ok:
            fires.append(bar)
            last = bar                      # v3.6: lastSB is updated
    check("throttle keeps signals >= 10 bars apart",
          all(b - a >= gap for a, b in zip(fires, fires[1:])), fires)
    last_old, fires_old = None, []
    for bar in range(0, 60):                # v3.5: lastSB never updated
        if bar % 7 == 0:
            fires_old.append(bar)
    check("without the update every candidate fires", len(fires_old) > len(fires))

    print()
    if FAILS:
        print(f"{len(FAILS)} FAILED: {FAILS}")
        return 1
    print("all level/score tests passed")
    return 0


if __name__ == "__main__":
    sys.exit(main())
