#!/usr/bin/env python3
"""Stage 35.2 - self-test for verify_historical_export.py.

There is no MT5 terminal here, so the exporter itself cannot be run. What CAN be tested is
the verifier: synthetic export sets are generated that mimic the exporter's exact schema
and its ta.rma recurrence, one clean and several deliberately broken, and the verifier must
reach the expected verdict for each. This tests the checker, not the market data.

Run: python3 research/scripts/25_exporter_selftest.py
"""
from __future__ import annotations

import csv
import os
import random
import shutil
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.abspath(os.path.join(HERE, "..", ".."))
VERIFIER = os.path.join(HERE, "verify_historical_export.py")
ROOT = "/tmp/fam_export_selftest"
SYM = "XAUUSD"

HEADER = [
    "time_server", "epoch", "open", "high", "low", "close",
    "tick_volume", "real_volume", "real_volume_available", "spread_points", "spread_price",
    "rsi_engine", "rsi_metaquotes",
    "atr14_engine", "atr_step_engine", "atr4_research_engine", "atr14_metaquotes",
    "in_requested_range", "warmup", "bar_complete",
    "hour", "minute", "dow",
    "is_gap_after_prev", "gap_minutes_before", "gap_kind",
]


class Rma:
    def __init__(self, n):
        self.n, self.c, self.v = n, 0, 0.0

    def update(self, s):
        if self.c < self.n:
            self.v += s
            self.c += 1
            if self.c < self.n:
                return None
            self.v /= self.n
            return self.v
        a = 1.0 / self.n
        self.v = a * s + (1 - a) * self.v
        return self.v


def build_rows(n=600, start_epoch=1388534400, seed=7, gap_at=None, gap_minutes=0):
    rng = random.Random(seed)
    up, dn, a14, a4, ast = Rma(14), Rma(14), Rma(14), Rma(4), Rma(14)
    prev_close = None
    prev_src = None
    rows = []
    t = start_epoch
    made = 0
    while made < n:
        if gap_at is not None and made == gap_at:
            t += gap_minutes * 60
        price = 1200 + rng.uniform(-3, 3)
        o, c = price, price + rng.uniform(-1, 1)
        h = max(o, c) + abs(rng.uniform(0, 0.6))
        l = min(o, c) - abs(rng.uniform(0, 0.6))
        o, h, l, c = round(o, 2), round(h, 2), round(l, 2), round(c, 2)
        tr = h - l
        if prev_close is not None:
            tr = max(tr, abs(h - prev_close), abs(l - prev_close))
        at = a14.update(tr)
        a4v = a4.update(tr)
        asv = ast.update(tr)
        rsi = None
        if prev_src is not None:
            ch = c - prev_src
            u = up.update(max(ch, 0.0))
            d = dn.update(max(-ch, 0.0))
            if u is not None and d is not None:
                rsi = 100.0 if d == 0 else (0.0 if u == 0 else 100 - 100 / (1 + u / d))
        rows.append([
            "", str(t), f"{o:.2f}", f"{h:.2f}", f"{l:.2f}", f"{c:.2f}",
            str(rng.randint(5, 90)), "0", "NO", str(rng.randint(15, 40)), f"{0.3:.2f}",
            "" if rsi is None else f"{rsi:.6f}", "",
            "" if at is None else f"{at:.6f}",
            "" if asv is None else f"{asv:.6f}",
            "" if a4v is None else f"{a4v:.6f}", "",
            "TRUE", ("TRUE" if made < 60 else "FALSE"), "TRUE",
            str((t // 3600) % 24), str((t // 60) % 60), "3",
            "FALSE", "0", "",
        ])
        if gap_at is not None and made == gap_at:
            rows[-1][23] = "TRUE"
            rows[-1][24] = str(max(gap_minutes - 1, 0))
            rows[-1][25] = "UNKNOWN_HOLE"
        prev_close, prev_src = c, c
        t += 60
        made += 1
    # fill the human-readable time column
    import datetime as dt
    for r in rows:
        r[0] = dt.datetime.utcfromtimestamp(int(r[1])).strftime("%Y.%m.%d %H:%M:%S")
    return rows


def write_case(name, rows, *, dup=False, negative_rsi=False, status="COMPLETE",
               flags=None, gaps_rows=1):
    d = os.path.join(ROOT, name)
    shutil.rmtree(d, ignore_errors=True)
    os.makedirs(d)
    if dup and len(rows) > 10:
        rows = rows[:5] + [rows[4]] + rows[5:]
    if negative_rsi:
        rows[100][11] = "-5.000000"
    years = {}
    for r in rows:
        years.setdefault(r[0][:4], []).append(r)
    for y, ys in years.items():
        with open(os.path.join(d, f"{SYM}_M1_{y}.csv"), "w", newline="") as fh:
            w = csv.writer(fh)
            w.writerow(HEADER)
            w.writerows(ys)
    with open(os.path.join(d, f"{SYM}_M1_YEARS.csv"), "w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["year", "file", "rows", "first_candle", "last_candle"])
        for y, ys in years.items():
            w.writerow([y, f"{SYM}_M1_{y}.csv", len(ys), ys[0][0], ys[-1][0]])
    with open(os.path.join(d, f"{SYM}_SYMBOL.csv"), "w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["field", "value"])
        for k, v in (("digits", "2"), ("point", "0.01"), ("trade_tick_size", "0.01"),
                     ("trade_tick_value", "1.0"), ("trade_contract_size", "100"),
                     ("terminal_maxbars", "100000"), ("m1_series_firstdate", "2014.01.01 00:00:00"),
                     ("exporter_version", "1.1.0")):
            w.writerow([k, v])
    flagged = [r for r in rows if r[23] == "TRUE"]
    with open(os.path.join(d, f"{SYM}_M1_GAPS.csv"), "w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["prev_time", "next_time", "missing_minutes", "gap_kind",
                    "prev_close", "next_open", "price_jump", "jump_in_points"])
        for r in flagged[:gaps_rows]:
            w.writerow(["x", "y", r[24], r[25], r[4], r[2], "0.00", "0"])
    st = {"exporter_version": "1.1.0", "status": status, "status_reason": "",
          "rows_written": str(len(rows)), "maxbars_limited": "NO", "history_clipped": "NO",
          "blocks_failed": "0", "blocks_partial": "0", "duplicate_times": "0"}
    st.update(flags or {})
    with open(os.path.join(d, f"{SYM}_M1_STATUS.csv"), "w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["field", "value"])
        for k, v in st.items():
            w.writerow([k, v])
    return d


def run(d, reference="600"):
    p = subprocess.run([sys.executable, VERIFIER, "--dir", d, "--symbol", SYM,
                        "--reference-bars", reference],
                       capture_output=True, text=True)
    tail = [ln for ln in p.stdout.splitlines() if ln.startswith("VERDICT")]
    return p.returncode, (tail[0] if tail else p.stdout[-200:] + p.stderr[-200:])


def main():
    shutil.rmtree(ROOT, ignore_errors=True)
    os.makedirs(ROOT, exist_ok=True)
    clean = build_rows(n=600, gap_at=300, gap_minutes=180)
    cases = [
        ("clean", write_case("clean", [list(r) for r in clean]), 0, "PASS"),
        ("duplicate_timestamp", write_case("dup", [list(r) for r in clean], dup=True), 2, "FAIL"),
        ("bad_rsi_value", write_case("badrsi", [list(r) for r in clean], negative_rsi=True), 2, "FAIL"),
        ("exporter_status_partial", write_case("partial", [list(r) for r in clean],
                                              status="PARTIAL"), 1, "PARTIAL"),
        ("maxbars_limited", write_case("maxbars", [list(r) for r in clean],
                                       flags={"maxbars_limited": "YES"}), 2, "FAIL"),
        ("reference_count_mismatch", write_case("count", [list(r) for r in clean]), 1, "PARTIAL"),
    ]
    print("=" * 78)
    print("self-test of verify_historical_export.py (fixtures, not market data)")
    print("=" * 78)
    ok = True
    for name, d, want_code, want_text in cases:
        ref = "700" if name == "reference_count_mismatch" else "600"
        code, line = run(d, ref)
        passed = (code == want_code) and (want_text in line)
        ok &= passed
        print(f"[{'OK ' if passed else 'BAD'}] {name:26} rc={code} want={want_code}  {line[:70]}")
    print()
    print("VERIFIER SELF-TEST:", "PASS" if ok else "FAIL")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
