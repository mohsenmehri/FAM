#!/usr/bin/env python3
"""verify_historical_export.py - independent verifier for FAM_Historical_Data_Exporter.mq5.

Runs on the exported CSV set with the Python standard library only (no pandas, no numpy),
so it can be executed on the same Windows machine that ran the exporter.

What it CAN prove
  * the files obey the declared schema and the declared column semantics;
  * the bars are chronologically ordered, with no duplicate timestamp;
  * the engine-exact RSI/ATR columns are reproducible from the exported OHLC with the
    Stage-24 ta.rma recurrence - i.e. the numbers were not typed in or patched;
  * the gap ledger reconciles with the per-row gap flags;
  * the per-year index agrees with what is actually in the yearly files;
  * whether the export is COMPLETE by the exporter's own stated definition.

What it CANNOT prove
  * that these bars are the bars the Strategy Tester used (see EXPORTER_DATA_CONTRACT.md);
  * that the row count is right because it equals 4,131,559 - equality of counts is not
    equality of data;
  * that any missing range was never traded.

Exit codes: 0 = PASS, 1 = PARTIAL, 2 = FAIL, 3 = cannot run (missing files).
"""
from __future__ import annotations

import argparse
import csv
import glob
import os
import sys
from dataclasses import dataclass, field

BAR_SECONDS = 60
EXPECTED_HEADER = [
    "time_server", "epoch", "open", "high", "low", "close",
    "tick_volume", "real_volume", "real_volume_available", "spread_points", "spread_price",
    "rsi_engine", "rsi_metaquotes",
    "atr14_engine", "atr_step_engine", "atr4_research_engine", "atr14_metaquotes",
    "in_requested_range", "warmup", "bar_complete",
    "hour", "minute", "dow",
    "is_gap_after_prev", "gap_minutes_before", "gap_kind",
]
REFERENCE_BARS = 4131559


@dataclass
class Check:
    name: str
    status: str  # PASS / FAIL / WARN / SKIP
    detail: str


@dataclass
class Report:
    checks: list = field(default_factory=list)

    def add(self, name: str, status: str, detail: str) -> None:
        self.checks.append(Check(name, status, detail))

    def counts(self) -> dict:
        out = {"PASS": 0, "FAIL": 0, "WARN": 0, "SKIP": 0}
        for c in self.checks:
            out[c.status] = out.get(c.status, 0) + 1
        return out


def read_status(path: str) -> dict:
    with open(path, newline="", encoding="utf-8", errors="replace") as fh:
        return {row[0]: row[1] for row in csv.reader(fh) if len(row) >= 2}


class Rma:
    """Stage-24 ta.rma: seed = mean of the first `length` samples, then alpha = 1/length."""

    __slots__ = ("count", "value", "length")

    def __init__(self, length: int) -> None:
        self.count = 0
        self.value = 0.0
        self.length = length

    def update(self, sample: float):
        if self.count < self.length:
            self.value += sample
            self.count += 1
            if self.count < self.length:
                return None
            self.value /= self.length
            return self.value
        alpha = 1.0 / self.length
        self.value = alpha * sample + (1.0 - alpha) * self.value
        return self.value


def fnum(text: str):
    text = (text or "").strip()
    if text == "":
        return None
    try:
        return float(text)
    except ValueError:
        return None


def decimals_ok(text: str, digits: int) -> bool:
    if "." not in text:
        return True
    frac = text.split(".", 1)[1]
    return len(frac) <= digits


def main() -> int:
    ap = argparse.ArgumentParser(description="Verify a FAM historical export directory.")
    ap.add_argument("--dir", required=True, help="folder containing the exported CSVs")
    ap.add_argument("--symbol", default="XAUUSD")
    ap.add_argument("--reference-bars", type=int, default=REFERENCE_BARS)
    ap.add_argument("--digits", type=int, default=None,
                    help="price decimals; read from <SYMBOL>_SYMBOL.csv when omitted")
    ap.add_argument("--tol", type=float, default=1e-6, help="indicator agreement tolerance")
    ap.add_argument("--out", default=None, help="write the report CSV here")
    args = ap.parse_args()

    rep = Report()
    d = args.dir
    sym = args.symbol
    status_path = os.path.join(d, f"{sym}_M1_STATUS.csv")
    if not os.path.isfile(status_path):
        print(f"FATAL: {status_path} not found. A run without a STATUS file is an "
              f"UNVERIFIED export, not a partial one.")
        return 3
    status = read_status(status_path)
    rep.add("status_file_present", "PASS", status_path)
    rep.add("exporter_status", "PASS" if status.get("status") == "COMPLETE" else "WARN",
            f"status={status.get('status')} reason={status.get('status_reason','')[:160]}")

    # ---- symbol spec
    spec_path = os.path.join(d, f"{sym}_SYMBOL.csv")
    digits = args.digits
    if os.path.isfile(spec_path):
        spec = read_status(spec_path)
        rep.add("symbol_spec_present", "PASS", spec_path)
        if digits is None:
            try:
                digits = int(spec.get("digits", "2"))
            except ValueError:
                digits = 2
        for key in ("digits", "point", "trade_tick_size", "trade_tick_value",
                    "trade_contract_size", "terminal_maxbars", "m1_series_firstdate"):
            rep.add(f"spec_{key}", "PASS" if spec.get(key) else "FAIL",
                    str(spec.get(key))[:80])
    else:
        rep.add("symbol_spec_present", "FAIL", f"{spec_path} missing")
        digits = 2 if digits is None else digits

    # ---- year files
    files = sorted(glob.glob(os.path.join(d, f"{sym}_M1_[0-9][0-9][0-9][0-9].csv")))
    if not files:
        files = sorted(glob.glob(os.path.join(d, f"{sym}_M1_ALL.csv")))
    if not files:
        rep.add("year_files", "FAIL", "no <SYMBOL>_M1_YYYY.csv file found")
        return 3
    rep.add("year_files", "PASS", f"{len(files)} file(s): {', '.join(os.path.basename(f) for f in files)}")

    header_ok = True
    rows = 0
    per_year = {}
    prev_epoch = None
    dup = 0
    non_mono = 0
    bad_prec = 0
    bad_ohlc = 0
    empty_rsi_after_ready = 0
    rsi_mismatch = 0
    atr_mismatch = 0
    worst_rsi = 0.0
    worst_atr = 0.0
    gap_rows_flagged = 0
    gap_minutes_sum = 0
    warmup_rows = 0
    kinds = {}
    first_row = True

    rsi_up, rsi_dn = Rma(14), Rma(14)
    atr14 = Rma(14)
    prev_close = None
    rsi_prev_src = None

    for path in files:
        with open(path, newline="", encoding="utf-8", errors="replace") as fh:
            rdr = csv.reader(fh)
            try:
                head = next(rdr)
            except StopIteration:
                rep.add(f"header:{os.path.basename(path)}", "FAIL", "empty file")
                header_ok = False
                continue
            if head != EXPECTED_HEADER:
                header_ok = False
                rep.add(f"header:{os.path.basename(path)}", "FAIL",
                        f"got {len(head)} columns, expected {len(EXPECTED_HEADER)}")
            for row in rdr:
                if len(row) != len(EXPECTED_HEADER):
                    rows += 1
                    bad_ohlc += 1
                    continue
                rec = dict(zip(EXPECTED_HEADER, row))
                rows += 1
                year = rec["time_server"][:4]
                per_year[year] = per_year.get(year, 0) + 1

                try:
                    epoch = int(rec["epoch"])
                except ValueError:
                    bad_ohlc += 1
                    continue
                if prev_epoch is not None:
                    if epoch == prev_epoch:
                        dup += 1
                    elif epoch < prev_epoch:
                        non_mono += 1
                if epoch % BAR_SECONDS != 0:
                    non_mono += 1
                prev_epoch = epoch

                for col in ("open", "high", "low", "close"):
                    if not decimals_ok(rec[col], digits):
                        bad_prec += 1
                        break
                o, h, l, c = (fnum(rec["open"]), fnum(rec["high"]),
                              fnum(rec["low"]), fnum(rec["close"]))
                if None in (o, h, l, c) or h < l or h < o or h < c or l > o or l > c:
                    bad_ohlc += 1
                if rec["bar_complete"] != "TRUE":
                    bad_ohlc += 1
                if rec["warmup"] == "TRUE":
                    warmup_rows += 1
                if rec["is_gap_after_prev"] == "TRUE":
                    gap_rows_flagged += 1
                    try:
                        gap_minutes_sum += int(rec["gap_minutes_before"] or 0)
                    except ValueError:
                        pass
                    k = rec["gap_kind"] or "EMPTY"
                    kinds[k] = kinds.get(k, 0) + 1

                # ---- engine-exact recomputation
                if c is None:
                    continue
                tr = h - l
                if prev_close is not None:
                    tr = max(tr, abs(h - prev_close), abs(l - prev_close))
                got_atr = atr14.update(tr)
                rsi_val = None
                if rsi_prev_src is not None:
                    change = c - rsi_prev_src
                    up = rsi_up.update(max(change, 0.0))
                    dn = rsi_dn.update(max(-change, 0.0))
                    if up is not None and dn is not None:
                        if dn == 0.0:
                            rsi_val = 100.0
                        elif up == 0.0:
                            rsi_val = 0.0
                        else:
                            rsi_val = 100.0 - 100.0 / (1.0 + up / dn)
                rsi_prev_src = c
                prev_close = c

                exp_atr = fnum(rec["atr14_engine"])
                if got_atr is None:
                    if exp_atr is not None:
                        atr_mismatch += 1
                elif exp_atr is None:
                    atr_mismatch += 1
                else:
                    delta = abs(exp_atr - got_atr)
                    worst_atr = max(worst_atr, delta)
                    if delta > args.tol * max(1.0, abs(got_atr)):
                        atr_mismatch += 1

                exp_rsi = fnum(rec["rsi_engine"])
                if rsi_val is None:
                    if exp_rsi is not None:
                        rsi_mismatch += 1
                elif exp_rsi is None:
                    empty_rsi_after_ready += 1
                else:
                    delta = abs(exp_rsi - rsi_val)
                    worst_rsi = max(worst_rsi, delta)
                    if delta > max(args.tol * 100.0, 1e-4):
                        rsi_mismatch += 1
                first_row = False

    rep.add("schema_header", "PASS" if header_ok else "FAIL",
            "all yearly files carry the declared 26-column header" if header_ok
            else "at least one file has a different header")
    rep.add("rows_total", "PASS", str(rows))
    rep.add("duplicate_timestamps", "PASS" if dup == 0 else "FAIL", str(dup))
    rep.add("non_monotonic_timestamps", "PASS" if non_mono == 0 else "FAIL", str(non_mono))
    rep.add("price_decimals_within_digits", "PASS" if bad_prec == 0 else "FAIL",
            f"{bad_prec} row(s) exceeded {digits} decimals")
    rep.add("ohlc_structural_validity", "PASS" if bad_ohlc == 0 else "FAIL",
            f"{bad_ohlc} invalid row(s)")
    rep.add("atr14_engine_recomputation", "PASS" if atr_mismatch == 0 else "FAIL",
            f"{atr_mismatch} mismatch(es), worst |delta| = {worst_atr:.3g}")
    rep.add("rsi_engine_recomputation", "PASS" if rsi_mismatch == 0 else "FAIL",
            f"{rsi_mismatch} mismatch(es), worst |delta| = {worst_rsi:.3g}, "
            f"{empty_rsi_after_ready} empty value(s) after warm-up")
    rep.add("warmup_rows_present", "PASS" if warmup_rows > 0 else "WARN",
            f"{warmup_rows} seeded warm-up bar(s) flagged")

    # ---- gap ledger reconciliation
    gaps_path = os.path.join(d, f"{sym}_M1_GAPS.csv")
    if os.path.isfile(gaps_path):
        g_rows, g_minutes = 0, 0
        with open(gaps_path, newline="", encoding="utf-8", errors="replace") as fh:
            rdr = csv.DictReader(fh)
            for r in rdr:
                g_rows += 1
                try:
                    g_minutes += int(r.get("missing_minutes") or 0)
                except ValueError:
                    pass
        rep.add("gap_ledger_rows", "PASS", str(g_rows))
        rep.add("gap_ledger_vs_row_flags", "PASS" if g_rows == gap_rows_flagged else "FAIL",
                f"ledger={g_rows} flagged_rows={gap_rows_flagged}")
        rep.add("gap_ledger_vs_minutes", "PASS" if g_minutes == gap_minutes_sum else "WARN",
                f"ledger_minutes={g_minutes} row_flag_minutes={gap_minutes_sum} "
                f"(a difference means the ledger cap or a year boundary cut the list)")
    else:
        rep.add("gap_ledger_rows", "SKIP", "no GAPS file (InpWriteGapFile may be false)")

    # ---- year index cross-check
    idx_path = os.path.join(d, f"{sym}_M1_YEARS.csv")
    if os.path.isfile(idx_path):
        ok = True
        with open(idx_path, newline="", encoding="utf-8", errors="replace") as fh:
            for r in csv.DictReader(fh):
                y = (r.get("year") or "").strip()
                try:
                    declared = int(r.get("rows") or 0)
                except ValueError:
                    declared = -1
                if per_year.get(y, 0) != declared:
                    ok = False
                    rep.add(f"year_index_{y}", "FAIL",
                            f"index says {declared}, file has {per_year.get(y, 0)}")
        rep.add("year_index_agrees", "PASS" if ok else "FAIL",
                "declared per-year counts match the files")
    else:
        rep.add("year_index_agrees", "FAIL", "YEAR index file missing")

    # ---- completeness against the Stage-24 reference count
    declared_rows = status.get("rows_written")
    rep.add("status_rows_vs_file_rows",
            "PASS" if str(rows) == str(declared_rows) else "FAIL",
            f"status={declared_rows} files={rows}")
    delta = rows - args.reference_bars
    rep.add("reference_bar_count", "WARN" if delta != 0 else "PASS",
            f"exported={rows} reference={args.reference_bars} delta={delta:+d}. "
            f"Equal counts do NOT prove equal data; a bar-by-bar comparison is required.")

    # ---- status flags that forbid COMPLETE
    # hard defects make the export unusable; soft ones only make it partial
    hard, soft = [], []
    if status.get("maxbars_limited") == "YES":
        hard.append("TERMINAL_MAXBARS clipped the series")
    if status.get("history_clipped") == "YES":
        hard.append("server history starts after the requested from-date")
    if status.get("blocks_failed", "0") not in ("0", ""):
        hard.append(f"{status.get('blocks_failed')} failed block(s)")
    if status.get("status") == "FAILED":
        hard.append("exporter wrote status=FAILED")
    if dup or non_mono or bad_ohlc:
        hard.append("duplicate / non-monotonic / invalid rows present")
    if status.get("blocks_partial", "0") not in ("0", ""):
        soft.append(f"{status.get('blocks_partial')} partial block(s)")
    if status.get("status") == "PARTIAL":
        soft.append(f"exporter wrote status=PARTIAL ({status.get('status_reason','')[:80]})")
    if hard:
        rep.add("completeness", "FAIL", "; ".join(hard))
    elif soft:
        rep.add("completeness", "WARN", "; ".join(soft))
    else:
        rep.add("completeness", "PASS", "no blocking condition")

    # ---- verdict
    counts = rep.counts()
    if counts["FAIL"]:
        verdict, code = "FAIL", 2
    elif counts["WARN"]:
        verdict, code = "PARTIAL", 1
    else:
        verdict, code = "PASS", 0

    print("=" * 78)
    print(f"FAM export verification | symbol={sym} | dir={d}")
    print(f"rows={rows} files={len(files)} digits={digits} warmup={warmup_rows}")
    print(f"per-year: " + ", ".join(f"{y}:{n}" for y, n in sorted(per_year.items())))
    print(f"gap kinds: " + (", ".join(f"{k}:{v}" for k, v in sorted(kinds.items())) or "none"))
    print("-" * 78)
    for c in rep.checks:
        print(f"[{c.status:4}] {c.name:32} {c.detail}")
    print("-" * 78)
    print(f"VERDICT: {verdict}  ({counts})")

    out = args.out or os.path.join(d, f"{sym}_VERIFY_REPORT.csv")
    with open(out, "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(["check", "status", "detail"])
        for c in rep.checks:
            w.writerow([c.name, c.status, c.detail])
        w.writerow(["VERDICT", verdict, str(counts)])
    print(f"report: {out}")
    return code


if __name__ == "__main__":
    sys.exit(main())
