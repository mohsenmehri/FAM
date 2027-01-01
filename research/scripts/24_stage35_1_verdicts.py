#!/usr/bin/env python3
"""Stage 35.1 - verdicts and the final SHA-256 manifest over every Stage-35 artefact."""
from __future__ import annotations

import glob
import os
import sys

import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from fam_common import REPO, TAB, sha256_file  # noqa: E402

VERDICTS = [
    ("M9-1", "A price archive exists somewhere in the delivery channel",
     "REPRODUCED AS ABSENT",
     "research/packages/DROPBOX_ARCHIVE_MANIFEST.txt is the CRC32/SHA-256 manifest of the four "
     "delivered archives (FAM_Backtest_Data_CSVs_Log_Settings_Reports.zip, "
     "FAM_Backtest_LargeCSV_DivergenceCandidates.zip, FAM_Backtest_Screenshots_PNG.zip and the "
     "remaining screenshot archive). Its per-file listing contains 22 non-image files: candidate CSVs, gate "
     "logs, PositionOpen* datasets, RX_* features/labels/manifest, ProfileStats, StepPlacement, "
     "MarketEdge, a single .log and a single .html quality report. It contains ZERO OHLC, bar, "
     "tick or price-series files. The absence of M1 is a property of the delivery channel, not of "
     "this workspace, so M1 stays BLOCKED for a reason that no amount of local searching can fix."),
    ("M9-2", "The absence of M1 is fixable by re-reading the same archives",
     "NO - NO-GO REMAINS",
     "Every archive in the manifest is already available locally (Div/** and research/packages/**); "
     "re-extracting them cannot produce a price series that is not in them. M1 must be produced by "
     "the terminal (FAM_Historical_Data_Exporter.mq5) or supplied from outside the channel."),
    ("M9-3", "The exporter closes the M1 gap on its own",
     "PARTLY - 1 of 2 gaps closed",
     "FAM_Historical_Data_Exporter.mq5 produces the bars needed for independent pivot re-derivation, "
     "BUT terminal history is not Strategy Tester history (HISTORICAL_DATA_CONTRACT.md §6). The "
     "exporter cannot prove what OHLC the Stage-24 backtest actually used; that needs the tester's "
     "own bars, i.e. a run with the tester-report export (M2/M3)."),
    ("419-1", "The 419 rank>1 rows are a distinct, valid candidate population",
     "REPRODUCED",
     "ALTERNATIVE_419_CANDIDATES.csv: 419 rivals across 402 states; 7,235 states had a single "
     "candidate; all 419 satisfy the same gap/span limits (8..150 / span<=90) as the executed ones, "
     "and all 419 are unique triples, none of which equals any executed rank-1 triple elsewhere"),
    ("419-2", "Why rank 1 won is a quality decision",
     "REFUTED - it is a scan-order decision",
     "419/419: the selected triple has an earlier-or-equal P1 and a longer-or-equal span (median "
     "advantage 7 bars); 419/419 share P3 exactly and 396/419 share P2, so the selection is a "
     "leftward P1 extension, i.e. the first valid triple in ascending P1 order"),
    ("419-3", "The discarded rivals are the weaker geometry",
     "REFUTED",
     "104 of 419 rivals carry a HIGHER research score than the executed triple (median score delta "
     "-5.35 in favour of the rivals); 103 events have BestRank != 1; 234 of 419 rivals have a larger "
     "ATR-normalised price prominence (median 1.9275 vs 1.8650). The 28/22/22/17/11 score is "
     "computed and logged but never used for selection"),
    ("419-4", "The executed trade result can be attributed to a rival",
     "FORBIDDEN",
     "No rival has a gate row, a fill or a matched outcome. Each row of ALTERNATIVE_419_CANDIDATES.csv "
     "carries trade_result_attributable = 'NO - no matched fill exists for this triple' and its "
     "verdict is UNKNOWN"),
    ("419-5", "Distinct genuinely new signals among the rivals",
     "819 TOTAL CONSIDERED, 0 EXECUTABLE",
     "419 rival triples + 7,637 executed = 8,056 constructions; 419 are distinct signals that were "
     "never executed, 0 of which can be priced today"),
    ("419-6", "This analysis duplicates Stage 34/35 findings",
     "PENDING STAGE-19 PACKAGE - NOT FINAL",
     "DUPLICATE: the 419 count and the rank distribution (Stage 34/35); the 'discarded silently' "
     "statement (Stage 35); the lag/match_bars rejection, already instrumented by Stage 20's "
     "LagExceeded = 1211 of 8,363 price pivots. NEW: the exact P1/P2/P3 comparison showing 419/419 "
     "share P3; the scan-order proof with span advantage; the score inversion (104/419) and the "
     "BestRank != 1 count (103 events)"),
    ("S19-1", "Stage 19 research status for A2",
     "PENDING - PACKAGE HELD BY USER",
     "Stage 19 has already been performed; its package is held separately by the user and is not in "
     "this repository (Div/ contains stage18 and stage20 only) nor in the delivery channel. "
     "Therefore: (a) no claim that Stage 19 is missing, and (b) no novelty verdict on the 402 / 419 / "
     "103 findings until that package is read. A2 (alternative-candidate selection) stays a reserved "
     "slot with preconditions that are PENDING, not unmet."),
    ("A1-1", "price_tolerance_atr = 0 equals a zero minimum pivot prominence",
     "REFUTED",
     "A1_FORMAL_SPECIFICATION.md §0: the tolerance has exactly four call sites (monotonicity at "
     "L17095, ReferenceSegmentClear at L17103, research scoring at L16899, S18 enumeration at "
     "L50424/L50976) and none of them is a prominence test. ReferenceFindPattern L17068-17146 "
     "contains no prominence term at all, so the engine has no minimum-prominence rule, not a zero one"),
    ("A1-2", "A1 can be tested without changing the pivot set",
     "REPRODUCED",
     "A1 keeps L1 (left=3, right=1, tie rule), L3 and L4 frozen, so the pivot set and the enumerated "
     "candidate set are identical to A0; only the decision changes"),
    ("A1-3", "A1's prominence filter has a material effect on signals",
     "MEASURED AS SMALL",
     "A1_THRESHOLD_EFFECT.csv: at h_floor 0.30 ATR it removes 54 of 7,637 signals (0.71%); at 0.50 "
     "318 (4.09%); at 1.00 3,572 (46.77%). Executed candidates already have p5 = 0.526 and median "
     "1.028 ATR because the zero-tolerance clearance is already a hard geometric filter"),
    ("A1-4", "Where A1 has leverage",
     "IN RANKING, NOT FILTERING",
     "A1_SUBSTITUTION_CHANNELS.csv: filter channel 54 events (A1a) or 2 substitutions + 52 losses "
     "(A1b at 0.30 ATR); ranking channel 103 events for score ranking (A1c) and 234 events for "
     "prominence ranking (A1d) - 2x to 4x the leverage of the filter channel"),
    ("DS-1", "The raw archives contain Deal/Position history",
     "NO",
     "The delivery-channel manifest lists no deals/orders/positions/tester-report file. The S24 "
     "ledger carries per-leg profit, event, bid/ask and OpenSwap, but no deal ticket, no commission, "
     "no close price and no order state. M2/M3 stay BLOCKED"),
    ("DS-2", "Account history can stand in for Strategy Tester history",
     "FORBIDDEN",
     "A live/account history belongs to a different run, symbol set and account. It must never be "
     "substituted for the tester's deal history; any such substitution would be a fabricated result"),
    ("DS-3", "The spread at the 44 negative-TP exits can be measured today",
     "ENTRY SIDE ONLY",
     "The ledger's CurrentBid/CurrentAsk give a measurable spread: median 0.32 USD/oz over 3,988 S24 "
     "rows (p95 0.66, max 2.92) and 0.265 at the last ladder step of the 44. The exit-side spread is "
     "not recorded, so the residual of -0.41..-0.52 median remains consistent with ~1.6x one spread "
     "but is NOT proven; the final cause stays withheld"),
    ("EXP-1", "FAM_Historical_Data_Exporter.mq5 meets the stage requirements",
     "REPRODUCED BY INSPECTION",
     "Script (OnStart only, no OnTick/OnTrade), zero trade functions, CopyRates/CopyBuffer in blocks "
     "with a series-right-edge re-read guard, duplicate control, non-monotonic control, gap log "
     "written separately with no synthetic rows, no unfinished bar, yearly CSVs, per-year record "
     "counts and first/last candle in SYMBOL_M1_YEARS.csv, symbol spec incl. Digits/Point/TickSize/"
     "TickValue/ContractSize, and the terminal-vs-tester caveat written into the manifest. NOT "
     "COMPILED OR RUN here - no MT5 terminal exists in this environment"),
    ("EXP-2", "The exporter output is equivalent to the tester's data",
     "NO - BY DESIGN",
     "HISTORICAL_DATA_CONTRACT.md §6: terminal bars, spread and tick_volume are neither comparable "
     "nor substitutable for tester real-tick data. Consistency is the strongest claim allowed"),
]


def main() -> None:
    v = pd.DataFrame(VERDICTS, columns=["id", "claim", "verdict", "evidence"])
    v.to_csv(os.path.join(TAB, "STAGE35_1_VERDICTS.csv"), index=False)
    print(v.verdict.value_counts().to_string())

    pats = ["research/tables/*STAGE35*.csv",
            "research/tables/ALTERNATIVE_419*.csv",
            "research/tables/A1_*.csv",
            "research/tables/EXACT_PIVOT*.csv",
            "research/tables/GEOMETRY_FEATURE_CONTRACT.csv",
            "research/tables/PIVOT_ALGORITHM_COMPARISON.csv",
            "research/tables/SYNTHETIC_TEST_RESULTS.csv",
            "research/tables/REJECTION_MECHANISM_AUDIT.csv",
            "research/tables/MULTISCALE_DIVERGENCE_RESEARCH.csv",
            "research/tables/NEGATIVE_TP_SOURCE_TEST.csv",
            "research/tables/REQUIRED_DATA_MANIFEST.csv",
            "research/reports/STAGE35*.md",
            "research/reports/ENGINE_CALL_GRAPH.md",
            "research/reports/ALTERNATIVE_ENGINE_SPECIFICATIONS.md",
            "research/reports/SHADOW_OBSERVER_SPECIFICATION.md",
            "research/reports/SHADOW_COMPARISON_DESIGN.md",
            "research/reports/A1_FORMAL_SPECIFICATION.md",
            "research/reports/HISTORICAL_DATA_CONTRACT.md",
            "research/reports/DATA_EXPORT_GUIDE_FA.md",
            "research/excel/STAGE35*.xlsx",
            "research/mq5/*.mq5",
            "research/scripts/verify_historical_export.py",
            "research/scripts/25_exporter_selftest.py"]
    files, seen, lines = [], set(), []
    for p in pats:
        files.extend(glob.glob(os.path.join(REPO, p)))
    for p in sorted(set(files)):
        if p in seen or not os.path.isfile(p):
            continue
        seen.add(p)
        lines.append(f"{sha256_file(p)}  {os.path.relpath(p, REPO)}")
    out = os.path.join(TAB, "SHA256SUMS.txt")
    with open(out, "w") as fh:
        fh.write("\n".join(lines) + "\n")
    print(f"sha256sums: {len(lines)} files -> {os.path.relpath(out, REPO)}")


if __name__ == "__main__":
    main()
