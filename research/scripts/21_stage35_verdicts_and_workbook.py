#!/usr/bin/env python3
"""Stage 35, part 3 - verdicts, required-data manifest, workbook, checksums."""
from __future__ import annotations

import glob
import os
import sys

import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from fam_common import EXC, REPO, REP, TAB, sha256_file  # noqa: E402

XL = os.path.join(EXC, "STAGE35_DIVERGENCE_ENGINE_AUDIT.xlsx")
NONE = "no artefact in this repository or in any delivered package"

VERDICTS = [
    ("35.1-a", "The 2,070/2,073 match is trade matching only, not evidence about divergence identity",
     "REPRODUCED",
     "STAGE35_PIVOT_IDENTITY_MATCH.csv: 8,056 constructions, 7,637 matched to a gate row by exact "
     "PivotKeys (100% of gate rows), 419 constructions with no gate row, 0 gate rows without a construction"),
    ("35.1-b", "The 542 divergence-identity discrepancies can be resolved by exact P1/P2/P3 price+RSI comparison",
     "PARTLY BLOCKED",
     "EXACT_PIVOT_IDENTITY_LEDGER.csv carries the P1/P2/P3 index/time/price/RSI for all 8,056 constructions, "
     "but the compared population is not in the repository; and no OHLC archive exists to re-derive the pivot "
     "prices independently. 7,637/7,637 gate rows match their construction, so the residual 419 are rank>1 "
     "discards, not identity conflicts"),
    ("35.1-c", "'167', '168', '169', '190' unexecuted signals are four different scopes",
     "REPRODUCED",
     "STAGE35_EXECUTION_SCOPES.csv: 169 = R33 OrderSend returned false; 168 = Final-Audit common-allow "
     "EXECUTION_FAILED; 190 = CoreRisk ledger EXECUTION_FAILED in a different run; 209 = same-direction block "
     "(not a failure). The number 167 is produced by no artefact -> NOT REPRODUCIBLE"),
    ("35.1-d", "5,929.86 is realised profit of completed setups, not unrealised",
     "REPRODUCED",
     "STAGE35_PROFIT_LABELS.csv: sum over all 2,073 opened setups = 5,929.86; the single EOT_OPEN row is booked "
     "0.00, so the completed-setup sum is identical. Official balance change 5,778.45 is REPORTED_ONLY"),
    ("35.1-e", "The end-of-test 151.41 loss is explained by real trades and settlement",
     "PARTLY BLOCKED",
     "DERIVED: 5,929.86 - 5,778.45 = 151.41; the ledger carries no P/L for the open setup, so the floating loss "
     "appears only in the MT5 balance. A deal-level confirmation needs the Deals table, which is " + NONE),
    ("35.1-f", "A final cause can be stated for the 44 negative-net TP exits",
     "NO - WITHHELD BY RULE",
     "NEGATIVE_TP_SOURCE_TEST.csv: 40 of 44 are volume-consistent; at step>=4 the shipped target IS net "
     "break-even (source L17221) and all 25 clean step-4/5 exits land 0.05-3.48 USD/oz BELOW it, i.e. negative "
     "by construction once the closing side is applied. That is an arithmetic mechanism, not a proven cause: "
     "commission, swap and deal-level fills are absent"),
    ("35.2", "The real trade path is reconstructed stage by stage with function names, lines and units",
     "REPRODUCED",
     "ENGINE_CALL_GRAPH.md: ReferenceLeft L16730, ReferenceIsPivot L16754, ReferenceAddPair L16772, "
     "ReferenceLineClear L16793, ReferenceSegmentClear L16807, ReferenceFindPattern L17068, ReferenceNewSignal "
     "L17148, P5_BuildPivotKeys L18808, ReferenceNetBreakEven L17203, ReferenceActiveTarget L17221"),
    ("35.2-b", "The effective ranking rule is documented in the EA",
     "NOT DOCUMENTED, MEASURED",
     "The scan returns the FIRST valid triple by ascending P1 -> longest span wins; 419 rank>1 constructions are "
     "dropped silently and never reach the gate"),
    ("35.3", "One pivot method is measurably better on real gold data",
     "BLOCKED",
     "PIVOT_ALGORITHM_COMPARISON.csv is measured on synthetic series only; the repository holds no M1 OHLC "
     "series, so confirmation delay, repaint and noise sensitivity cannot be measured on real gold"),
    ("35.3-b", "A pivot method is better because it produces more signals",
     "REJECTED A PRIORI",
     "SYNTHETIC_TEST_RESULTS.csv + PIVOT_ALGORITHM_COMPARISON.csv: candidates A-D all find the same 2 ground-truth "
     "pivots; C_adaptive adds 25% more pivots, doubles noise sensitivity and costs ~500x more CPU, with no "
     "gain in ground-truth detection"),
    ("35.4", "The divergence geometry can be expressed as numeric, zoom-free features",
     "REPRODUCED",
     "GEOMETRY_FEATURE_CONTRACT.csv: 14 features with formula, unit, normaliser, causal window and the "
     "zoom-dependent quantities that are explicitly forbidden"),
    ("35.5", "The rejection mechanisms can be split into quality-adding, redundant, non-stationary and destructive",
     "PARTLY MEASURED",
     "REJECTION_MECHANISM_AUDIT.csv (29 rows): max_gap=150 is dead code (max_span=90 binds first); the min_gap=8 "
     "floor piles up; zone filters are DONT_CARE i.e. non-binding; 5,309 of 7,637 candidates die at the gate for "
     "reasons recorded per row. Blanket loosening is refused; a per-family recovery is UNKNOWN without fills"),
    ("35.6", "Multiscale confirmation adds information beyond re-measuring the same structure",
     "NO EVIDENCE",
     "MULTISCALE_DIVERGENCE_RESEARCH.csv + SYNTHETIC_TEST_RESULTS.csv: multi-scale agreement produced an "
     "identical pivot set to the fixed 3/1 rule (189 vs 189, difference 0), i.e. it did not filter "
     "anything. Real-data MINOR/MID/MAJOR comparison is BLOCKED because only MINOR is enabled in the "
     "shipped set (Scale=2 for all 8,056 rows)"),
    ("35.7", "Five genuinely different architectures are specified",
     "REPRODUCED",
     "ALTERNATIVE_ENGINE_SPECIFICATIONS.md: E0 Control, A1 normalised geometry, A2 adaptive pivot, A3 multiscale, "
     "A4 hybrid (declared inadmissible for now)"),
    ("35.8", "Validation with trading metrics for the new architectures",
     "BLOCKED",
     "No new engine has a backtest; calling any of them profitable would violate the execution-path-matching rule. "
     "The entire history is already observed, so no independent holdout exists"),
    ("35.9", "The synthetic battery passes for the mandatory properties",
     "PARTLY PASS",
     "SYNTHETIC_TEST_RESULTS.csv: 26 PASS / 3 FAIL. Passes include LONG/SHORT symmetry, price-rescale invariance, "
     "future-data invariance, unconfirmed-last-bar, flat-tick series, missing block. Fails: F_noise misses both "
     "ground-truth divergences; multi-scale filtering adds nothing"),
    ("35.10", "A shadow observer can compare several engines in one diagnostic backtest with no orders",
     "SPECIFIED, NOT BUILT",
     "SHADOW_OBSERVER_SPECIFICATION.md: shared indicator pass, per-bar decision vector, decision_hash, "
     "compile-time SHADOW_ONLY guard around OrderSend, Control self-validation against stage18_cand.tsv"),
    ("M9", "A price archive exists somewhere in the delivery channel",
     "REPRODUCED AS ABSENT",
     "research/packages/DROPBOX_ARCHIVE_MANIFEST.txt (the Dropbox CRC32/SHA-256 manifest of all "
     "delivered archives) lists 22 non-image files - candidate CSVs, gate logs, PositionOpen "
     "datasets, RX_* features/labels/manifest, ProfileStats, StepPlacement, MarketEdge, one .log "
     "and one .html report - and zero OHLC/bar/tick/price-series files. M1 is therefore missing "
     "from the channel itself, not from this workspace: local re-extraction cannot produce it, so "
     "the BLOCKED verdict for M1 survives every local search. Effect on the final verdict: M1 can "
     "only be closed by running FAM_Historical_Data_Exporter.mq5 in a terminal (which yields "
     "terminal bars, still not tester bars) or by supplying a series from outside the channel; "
     "until then 35.3/35.4 stay analytical and the NO-GO is unchanged. Its limitations: the "
     "manifest proves what was delivered, not what the broker or the tester held, and it says "
     "nothing about tick data (M7) beyond the same absence. "
     "Evidence path: research/packages/DROPBOX_ARCHIVE_MANIFEST.txt; manifest row M9."),
    ("overall", "A new divergence engine should be implemented for trading now",
     "NO-GO",
     "The cheapest defensible next step is the Observer, not a new engine: A1 (normalised geometry) is the only "
     "architecture that can be tested without changing pivot identity, and it currently has zero execution "
     "evidence"),
]

MANIFEST = [
    ("M1", "M1 XAUUSD OHLC (bid) series for the full 12-year test window",
     "Why: the only way to re-derive pivot prices, measure real pivot prominence, confirmation delay, repaint "
     "and noise sensitivity, and verify the 542 identity discrepancies independently.",
     "UTC seconds + O/H/L/C/tick_volume", "M1 (M5/M15 derivable, keep M1)", "35.1, 35.3, 35.4, 35.5",
     "BLOCKING - without it 35.3 and 35.4 stay analytical"),
    ("M2", "Deal-level history (Deals table) for the S24 backtest",
     "Why: commission, swap, close price and close time per position; needed to state the cost mechanics of the "
     "44 negative-net TP exits instead of inferring them.",
     "deal ticket, position id, time, price, volume, profit, commission, swap", "per deal",
     "35.1-f, 35.5", "BLOCKING for a final cause statement"),
    ("M3", "Positions/Orders table for the S24 run",
     "Why: real TP price per position, order state, and the exact moment of close; none of these exist in any "
     "current artefact.", "ticket, open/close time, open/close price, sl, tp, state", "per position",
     "35.1-f, 35.8", "BLOCKING for target-vs-fill verification"),
    ("M4", "The exact Stage-24 build (source + compiled EX5 + .set) that produced `stage18_cand.tsv`",
     "Why: confirm the candidate log came from the same binary as the ledger; otherwise cross-artefact joins are "
     "not provable.", "file hashes", "one build", "35.1, 35.2", "BLOCKING for provenance"),
    ("M5", "The 542 divergence-identity discrepancy list as delivered in the earlier audit",
     "Why: the population being reconciled is not in the repository, so the comparison cannot be reproduced "
     "row-by-row.", "2 x pivot identity + claimed reason", "per row", "35.1-b", "BLOCKING for that single item"),
    ("M6", "A second, genuinely unused M1 window (a different instrument or an embargoed tail kept sealed)",
     "Why: every slice of the delivered history has been observed, so no honest out-of-sample statement is "
     "possible today.", "same as M1", "M1", "35.8", "BLOCKING for any generalisation claim"),
    ("M7", "Tick data or at minimum bid/ask at fill time for the 44 losers",
     "Why: the closing leg spread is the remaining unknown between net break-even and the realised exit.",
     "time, bid, ask", "per tick or per second", "35.1-f", "IMPORTANT, not blocking for the mechanism"),
    ("M8", "MID_MAJOR and MAJOR candidate logs (use_mid_major / use_major enabled)",
     "Why: all 8,056 constructions are Scale=MINOR; a multiscale claim cannot be measured from one scale.",
     "same schema as stage18_cand.tsv", "per construction", "35.6", "BLOCKING for 35.6"),
    ("M9", "A price archive anywhere in the delivery channel",
     "Why: the Dropbox CRC32/SHA-256 manifest of all delivery archives "
     "(research/packages/DROPBOX_ARCHIVE_MANIFEST.txt) lists 22 non-image files - candidate CSVs, gate "
     "logs, feature/label datasets, one .log, one .html report - and zero OHLC or bar series. The absence "
     "of M1 is therefore a property of the delivery channel, not of this workspace.",
     "OHLC series or bar archive", "M1 or finer", "35.3, 35.4",
     "CONFIRMS the BLOCKED verdict for M1 - it is not an oversight"),
]


def main() -> None:
    v = pd.DataFrame(VERDICTS, columns=["id", "claim", "verdict", "evidence"])
    v.to_csv(os.path.join(TAB, "STAGE35_VERDICTS.csv"), index=False)
    m = pd.DataFrame(MANIFEST, columns=["id", "item", "why_needed", "format", "granularity",
                                        "needed_for", "severity"])
    m.to_csv(os.path.join(TAB, "REQUIRED_DATA_MANIFEST.csv"), index=False)
    print("verdicts:", v.verdict.value_counts().to_dict())
    print("manifest rows:", len(m))

    book = {
        "00_README": pd.DataFrame({
            "sheet": ["STAGE35_DIVERGENCE_ENGINE_AUDIT"],
            "content": ["Stage 35 - deep divergence engine reconstruction, audit corrections and "
                        "architecture research. Every number is traceable to a table in "
                        "research/tables/ and to a script in research/scripts/19-21."],
            "rule": ["no new engine may send orders; no performance claim is made for A1-A4"]}),
    }
    order = ["STAGE35_VERDICTS", "REQUIRED_DATA_MANIFEST", "STAGE35_DATA_INTEGRITY",
             "STAGE35_PIVOT_IDENTITY_MATCH", "EXACT_PIVOT_IDENTITY_LEDGER",
             "STAGE35_EXECUTION_SCOPES", "STAGE35_PROFIT_LABELS", "NEGATIVE_TP_SOURCE_TEST",
             "GEOMETRY_FEATURE_CONTRACT", "PIVOT_ALGORITHM_COMPARISON", "SYNTHETIC_TEST_RESULTS",
             "REJECTION_MECHANISM_AUDIT", "MULTISCALE_DIVERGENCE_RESEARCH"]
    for name in order:
        path = os.path.join(TAB, name + ".csv")
        if os.path.exists(path):
            df = pd.read_csv(path)
            if name == "EXACT_PIVOT_IDENTITY_LEDGER":
                df = df.head(8056)
            book[name[:31]] = df
    with pd.ExcelWriter(XL, engine="openpyxl") as xl:
        for sheet, df in book.items():
            df.to_excel(xl, sheet_name=sheet[:31], index=False)
    print("workbook:", os.path.relpath(XL, REPO), len(book), "sheets")

    # checksums over every Stage-35 artefact
    arts = []
    for pat in ("research/tables/*STAGE35*.csv", "research/tables/EXACT_PIVOT*.csv",
                "research/tables/GEOMETRY_FEATURE_CONTRACT.csv",
                "research/tables/PIVOT_ALGORITHM_COMPARISON.csv",
                "research/tables/SYNTHETIC_TEST_RESULTS.csv",
                "research/tables/REJECTION_MECHANISM_AUDIT.csv",
                "research/tables/MULTISCALE_DIVERGENCE_RESEARCH.csv",
                "research/tables/NEGATIVE_TP_SOURCE_TEST.csv",
                "research/tables/REQUIRED_DATA_MANIFEST.csv",
                "research/reports/STAGE35*.md", "research/reports/ENGINE_CALL_GRAPH.md",
                "research/reports/ALTERNATIVE_ENGINE_SPECIFICATIONS.md",
                "research/reports/SHADOW_OBSERVER_SPECIFICATION.md",
                "research/excel/STAGE35*.xlsx"):
        arts.extend(glob.glob(os.path.join(REPO, pat)))
    seen, lines = set(), []
    for p in sorted(set(arts)):
        if p in seen or not os.path.isfile(p):
            continue
        seen.add(p)
        lines.append(f"{sha256_file(p)}  {os.path.relpath(p, REPO)}")
    out = os.path.join(TAB, "SHA256SUMS.txt")
    with open(out, "w") as fh:
        fh.write("\n".join(lines) + "\n")
    print("sha256sums:", len(lines), "files")


if __name__ == "__main__":
    main()
