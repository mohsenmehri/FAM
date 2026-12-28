#!/usr/bin/env python3
"""
Stage 12.1 — Backtest Reconstruction & Unified Research Dataset.
Streams all 8 Stage 11 joined zip archives (using S11_D6! for D6) and produces:
  - results/03_eight_backtests_master_metrics.csv
  - results/04_unified_7637_signal_matrix.csv
  - results/05_unique_observed_trade_ledger.csv
  - results/06_cross_run_outcome_discrepancies.csv
  - results/07_unique_stop_ledger.csv
  - results/08_r36_risk_ledger.csv
"""
import csv
import io
import zipfile
from collections import defaultdict
from pathlib import Path

RUNS = ["R0", "HB5", "SOFT", "B2", "C2", "B9", "D6", "D8"]
OUT_DIR = Path("FAM_Stage12_Advanced_Signal_Recovery/results")
OUT_DIR.mkdir(parents=True, exist_ok=True)


def iter_csv_from_zip(zf: zipfile.ZipFile, name: str):
    with zf.open(name) as raw:
        text_stream = io.TextIOWrapper(raw, encoding="utf-8-sig", errors="replace", newline="")
        first = text_stream.readline()
        if not first.lower().startswith("sep="):
            text_stream = io.TextIOWrapper(zf.open(name), encoding="utf-8-sig", errors="replace", newline="")
        reader = csv.DictReader(text_stream)
        for row in reader:
            yield row


def to_float(v, default=0.0):
    try:
        return float(v)
    except (TypeError, ValueError):
        return default


def to_int(v, default=0):
    try:
        return int(float(v))
    except (TypeError, ValueError):
        return default


def main():
    master_rows = []
    # signal_id -> {meta..., runs: {run_id: {...}}}
    signals = {}
    r36_ledger = []
    stop_records = defaultdict(lambda: {"runs": [], "setup_ids": {}, "screenshots": {}, "pnl": {}, "r36_min_gross": {}, "r36_status": {}, "meta": {}})
    discrepancies = []

    for run_id in RUNS:
        zpath = Path(f"/tmp/fam_s12_work/{run_id}_full.zip")
        print(f"Processing {run_id} from {zpath} ...")
        with zipfile.ZipFile(zpath) as zf:
            names = zf.namelist()
            sg_name = next(n for n in names if "Phase5_SignalGate" in n)
            lbl_name = next(n for n in names if "RX_XAUUSD_RX_1388707200_XAUUSD_Labels.csv" in n)
            r36_name = next(n for n in names if "FAM_R36B_FIX2" in n)
            stop_pngs = [n for n in names if n.lower().endswith(".png") and "StopScreenshots" in n]

            # Index stop screenshots by SetupID token like _S411_
            png_by_setup = {}
            for p in stop_pngs:
                fname = Path(p).name
                parts = fname.split("_")
                for part in parts:
                    if part.startswith("S") and part[1:].isdigit():
                        sid_num = int(part[1:])
                        png_by_setup[sid_num] = p

            # 1) Read RX_Labels (SetupID -> outcome)
            labels = {}
            for row in iter_csv_from_zip(zf, lbl_name):
                sid = to_int(row.get("SetupID"))
                if sid > 0:
                    labels[sid] = row

            # 2) Read R36B_FIX2 (SetupID -> virtual path)
            r36_by_setup = {}
            for row in iter_csv_from_zip(zf, r36_name):
                sid = to_int(row.get("SetupID"))
                if sid > 0:
                    r36_by_setup[sid] = row

            # 3) Read SignalGate (all 7,637 raw signals)
            setup_to_signal = {}
            completed = 0
            wins = 0
            loss_tp = 0
            stops = 0
            eot_open = 0
            gross_win = 0.0
            gross_loss = 0.0
            net_usd = 0.0
            step4p = 0
            step5 = 0
            rej_filter = 0
            rej_invalid = 0
            exec_failed = 0
            bypassed = 0
            conc_blocked = 0
            unknown_accepted = 0

            # Track balance DD from chronological completed trades
            bal_curve = []

            for row in iter_csv_from_zip(zf, sg_name):
                sig_id = to_int(row.get("SignalID"))
                setup_id = to_int(row.get("SetupID"))
                gate = (row.get("GateDecision") or "").strip()
                exec_st = (row.get("ExecutionStatus") or "").strip()
                conc_st = (row.get("ConcurrencyStatus") or "").strip()

                if sig_id not in signals:
                    signals[sig_id] = {
                        "SignalID": sig_id,
                        "SignalTime": row.get("SignalTime", ""),
                        "Direction": row.get("Direction", ""),
                        "RSI_M5_Slope5": row.get("RSI_M5_Slope5", ""),
                        "GannDirection": row.get("GannDirection", ""),
                        "GannAligned": row.get("GannAligned", ""),
                        "DI_AgainstCount": row.get("DI_AgainstCount", ""),
                        "DI_WithCount": row.get("DI_WithCount", ""),
                        "ATR_M1": row.get("ATR_M1", ""),
                        "ReferencePrice": row.get("ReferencePrice", ""),
                        "runs": {},
                    }

                if gate == "REJECT_FILTER":
                    rej_filter += 1
                elif gate == "REJECT_INVALID":
                    rej_invalid += 1
                elif gate == "BYPASS":
                    bypassed += 1

                if exec_st == "EXECUTION_FAILED":
                    exec_failed += 1
                if conc_st and conc_st not in ("", "FREE", "OK", "ALLOWED"):
                    conc_blocked += 1

                lbl = labels.get(setup_id) if setup_id > 0 else None
                if setup_id > 0:
                    setup_to_signal[setup_id] = sig_id

                final_event = ""
                final_profit = ""
                max_step = ""
                close_time = ""
                is_finalized = ""
                is_censored = ""

                if lbl is not None:
                    final_event = (lbl.get("FinalEvent") or "").strip()
                    close_time = (lbl.get("CloseTime") or "").strip()
                    is_finalized = (lbl.get("IsFinalized") or "").strip()
                    is_censored = (lbl.get("IsCensored") or "").strip()
                    pnl = to_float(lbl.get("FinalProfit"))
                    ms = to_int(lbl.get("MaxStep"))
                    final_profit = f"{pnl:.2f}"
                    max_step = str(ms)

                    if is_finalized == "1" and final_event not in ("EOT_OPEN", ""):
                        completed += 1
                        net_usd += pnl
                        if pnl > 0:
                            gross_win += pnl
                        elif pnl < 0:
                            gross_loss += abs(pnl)
                        if ms >= 4:
                            step4p += 1
                        if ms >= 5:
                            step5 += 1
                        bal_curve.append((close_time, pnl))

                        if final_event in ("ACCOUNT_STOP", "STOP", "STOP_OUT") or "STOP" in final_event:
                            stops += 1
                            sr = stop_records[sig_id]
                            sr["runs"].append(run_id)
                            sr["setup_ids"][run_id] = setup_id
                            sr["pnl"][run_id] = round(pnl, 2)
                            if setup_id in png_by_setup:
                                sr["screenshots"][run_id] = png_by_setup[setup_id]
                            if setup_id in r36_by_setup:
                                r36r = r36_by_setup[setup_id]
                                sr["r36_min_gross"][run_id] = round(to_float(r36r.get("MinGross")), 2)
                                sr["r36_status"][run_id] = r36r.get("Status", "")
                            if not sr["meta"]:
                                sr["meta"] = {
                                    "SignalTime": row.get("SignalTime", ""),
                                    "Direction": row.get("Direction", ""),
                                    "RSI_M5_Slope5": row.get("RSI_M5_Slope5", ""),
                                    "GannAligned": row.get("GannAligned", ""),
                                    "DI_AgainstCount": row.get("DI_AgainstCount", ""),
                                    "ReferencePrice": row.get("ReferencePrice", ""),
                                }
                        elif pnl > 0:
                            wins += 1
                        else:
                            loss_tp += 1
                    else:
                        if final_event == "EOT_OPEN" or is_censored == "1":
                            eot_open += 1
                elif gate in ("ALLOW", "PASS", "ACCEPT") and exec_st in ("EXECUTED", "FILLED", "OPENED"):
                    unknown_accepted += 1

                signals[sig_id]["runs"][run_id] = {
                    "gate": gate,
                    "exec": exec_st,
                    "setup_id": setup_id if setup_id > 0 else "",
                    "event": final_event,
                    "pnl": final_profit,
                    "max_step": max_step,
                    "close_time": close_time,
                }

            # Balance DD calculation
            bal_curve.sort(key=lambda x: x[0])
            eq = 0.0
            peak = 0.0
            max_dd = 0.0
            for _, p in bal_curve:
                eq += p
                if eq > peak:
                    peak = eq
                dd = peak - eq
                if dd > max_dd:
                    max_dd = dd

            # R36 summary & ledger
            r36_ge900 = 0
            r36_ge3000 = 0
            r36_ge10000 = 0
            r36_worst = 0.0
            for sid, r36r in r36_by_setup.items():
                mg = to_float(r36r.get("MinGross"))
                if mg <= -900:
                    r36_ge900 += 1
                if mg <= -3000:
                    r36_ge3000 += 1
                if mg <= -10000:
                    r36_ge10000 += 1
                if mg < r36_worst:
                    r36_worst = mg
                r36_ledger.append({
                    "run_id": run_id,
                    "SetupID": sid,
                    "SignalID": setup_to_signal.get(sid, ""),
                    "Status": r36r.get("Status", ""),
                    "Side": r36r.get("Side", ""),
                    "InitialStep": r36r.get("InitialStep", ""),
                    "FinalStep": r36r.get("FinalStep", ""),
                    "MinGross": round(mg, 2),
                    "MaxGross": round(to_float(r36r.get("MaxGross")), 2),
                    "LastGross": round(to_float(r36r.get("LastGross")), 2),
                    "Samples": r36r.get("Samples", ""),
                    "BalanceAtCapture": r36r.get("BalanceAtCapture", ""),
                    "EquityAtCapture": r36r.get("EquityAtCapture", ""),
                })

            pf = round(gross_win / gross_loss, 3) if gross_loss > 0 else 0.0
            step4_pct = round(100.0 * step4p / completed, 2) if completed else 0.0
            step5_pct = round(100.0 * step5 / completed, 2) if completed else 0.0

            mrow = {
                "run_id": run_id,
                "completed": completed,
                "wins": wins,
                "loss_tp": loss_tp,
                "stops": stops,
                "eot_open": eot_open,
                "net_usd": round(net_usd, 2),
                "profit_factor": pf,
                "step4_plus_count": step4p,
                "step4_plus_pct": step4_pct,
                "step5_count": step5,
                "step5_pct": step5_pct,
                "balance_dd_usd": round(max_dd, 2),
                "r36_count": len(r36_by_setup),
                "r36_ge900": r36_ge900,
                "r36_ge3000": r36_ge3000,
                "r36_ge10000": r36_ge10000,
                "r36_worst_min_gross": round(r36_worst, 2),
                "reject_filter": rej_filter,
                "reject_invalid": rej_invalid,
                "exec_failed": exec_failed,
                "bypassed": bypassed,
                "unknown_accepted_no_label": unknown_accepted,
            }
            master_rows.append(mrow)
            print(
                f"  {run_id:4s}: Completed={completed} | Wins={wins} | LossTP={loss_tp} | Stops={stops} "
                f"| Net={net_usd:.2f} | PF={pf:.3f} | S4+={step4_pct:.2f}% | S5={step5_pct:.2f}% "
                f"| BalDD={max_dd:.2f} | R36>=900={r36_ge900} worst={r36_worst:.2f}"
            )

    # Write 03_eight_backtests_master_metrics.csv
    with (OUT_DIR / "03_eight_backtests_master_metrics.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(master_rows[0].keys()))
        w.writeheader()
        w.writerows(master_rows)

    # Write 04_unified_7637_signal_matrix.csv
    matrix_fields = [
        "SignalID", "SignalTime", "Direction", "RSI_M5_Slope5",
        "GannDirection", "GannAligned", "DI_AgainstCount", "DI_WithCount",
        "ATR_M1", "ReferencePrice",
    ]
    for r in RUNS:
        matrix_fields.extend([f"{r}_gate", f"{r}_setup", f"{r}_event", f"{r}_pnl", f"{r}_maxstep"])

    with (OUT_DIR / "04_unified_7637_signal_matrix.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=matrix_fields)
        w.writeheader()
        for sig_id in sorted(signals):
            s = signals[sig_id]
            out = {k: s[k] for k in matrix_fields[:10]}
            for r in RUNS:
                rd = s["runs"].get(r, {})
                out[f"{r}_gate"] = rd.get("gate", "")
                out[f"{r}_setup"] = rd.get("setup_id", "")
                out[f"{r}_event"] = rd.get("event", "")
                out[f"{r}_pnl"] = rd.get("pnl", "")
                out[f"{r}_maxstep"] = rd.get("max_step", "")
            w.writerow(out)

    # Write 05_unique_observed_trade_ledger.csv & 06_cross_run_outcome_discrepancies.csv
    unique_trades = []
    for sig_id in sorted(signals):
        s = signals[sig_id]
        obs = {}
        for r in RUNS:
            rd = s["runs"].get(r, {})
            if rd.get("event"):
                obs[r] = rd
        if not obs:
            continue
        events = set(v["event"] for v in obs.values())
        pnls = set(v["pnl"] for v in obs.values())
        steps = set(v["max_step"] for v in obs.values())
        has_disc = len(events) > 1 or len(pnls) > 1 or len(steps) > 1
        first_r = next(iter(obs))
        first_v = obs[first_r]
        unique_trades.append({
            "SignalID": sig_id,
            "SignalTime": s["SignalTime"],
            "Direction": s["Direction"],
            "RSI_M5_Slope5": s["RSI_M5_Slope5"],
            "GannAligned": s["GannAligned"],
            "DI_AgainstCount": s["DI_AgainstCount"],
            "observed_in_runs": "|".join(obs.keys()),
            "observed_run_count": len(obs),
            "first_run": first_r,
            "first_event": first_v["event"],
            "first_pnl": first_v["pnl"],
            "first_max_step": first_v["max_step"],
            "has_cross_run_discrepancy": 1 if has_disc else 0,
        })
        if has_disc:
            discrepancies.append({
                "SignalID": sig_id,
                "SignalTime": s["SignalTime"],
                "Direction": s["Direction"],
                "distinct_events": "|".join(sorted(events)),
                "distinct_pnls": "|".join(sorted(pnls)),
                "distinct_maxsteps": "|".join(sorted(steps)),
                "per_run_detail": ";".join(
                    f"{r}:{v['event']}/{v['pnl']}/S{v['max_step']}" for r, v in obs.items()
                ),
            })

    with (OUT_DIR / "05_unique_observed_trade_ledger.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(unique_trades[0].keys()))
        w.writeheader()
        w.writerows(unique_trades)

    with (OUT_DIR / "06_cross_run_outcome_discrepancies.csv").open("w", newline="", encoding="utf-8") as f:
        fnames = [
            "SignalID", "SignalTime", "Direction", "distinct_events",
            "distinct_pnls", "distinct_maxsteps", "per_run_detail",
        ]
        w = csv.DictWriter(f, fieldnames=fnames)
        w.writeheader()
        w.writerows(discrepancies)

    # Write 07_unique_stop_ledger.csv
    stop_rows = []
    for sig_id in sorted(stop_records):
        sr = stop_records[sig_id]
        m = sr["meta"]
        worst_r36 = min(sr["r36_min_gross"].values()) if sr["r36_min_gross"] else ""
        stop_rows.append({
            "SignalID": sig_id,
            "SignalTime": m.get("SignalTime", ""),
            "Direction": m.get("Direction", ""),
            "RSI_M5_Slope5": m.get("RSI_M5_Slope5", ""),
            "GannAligned": m.get("GannAligned", ""),
            "DI_AgainstCount": m.get("DI_AgainstCount", ""),
            "ReferencePrice": m.get("ReferencePrice", ""),
            "stopped_in_runs": "|".join(sr["runs"]),
            "stopped_run_count": len(sr["runs"]),
            "setup_ids_by_run": ";".join(f"{k}:{v}" for k, v in sr["setup_ids"].items()),
            "pnl_by_run": ";".join(f"{k}:{v}" for k, v in sr["pnl"].items()),
            "r36_worst_min_gross": worst_r36,
            "r36_status_by_run": ";".join(f"{k}:{v}" for k, v in sr["r36_status"].items()),
            "screenshot_paths": ";".join(f"{k}:{v}" for k, v in sr["screenshots"].items()),
        })

    with (OUT_DIR / "07_unique_stop_ledger.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(stop_rows[0].keys()))
        w.writeheader()
        w.writerows(stop_rows)

    # Write 08_r36_risk_ledger.csv
    with (OUT_DIR / "08_r36_risk_ledger.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(r36_ledger[0].keys()))
        w.writeheader()
        w.writerows(r36_ledger)

    print(f"\nDONE! Unique observed signals={len(unique_trades)}, discrepancies={len(discrepancies)}, unique stops={len(stop_rows)}, R36 rows={len(r36_ledger)}")


if __name__ == "__main__":
    main()
