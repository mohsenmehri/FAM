#!/usr/bin/env python3
"""Stage 34, part 3 - verdicts, required raw archives, Excel workbook, target check."""
from __future__ import annotations

import json
import os
import sys

import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from fam_common import REPO, TAB  # noqa: E402

PKG = os.path.join(REPO, "research", "packages")
S26 = os.path.join(PKG, "FAM_Stage26_Adaptive_Ladder_Risk_Research (1)", "results")
S24C = os.path.join(PKG, "FAM_Stage24_CoreRisk_Research",
                    "FAM_Stage24_CoreRisk_Research", "results")
S24A = os.path.join(PKG, "FAM_Stage24_Final_Audit", "results")
XL = os.path.join(REPO, "research", "excel", "STAGE34_COMPLETE_FORENSICS.xlsx")
T = lambda n: pd.read_csv(os.path.join(TAB, n))  # noqa: E731


def targets() -> pd.DataFrame:
    st = pd.read_csv(os.path.join(TAB, "STAGE34_PROFIT_DECOMPOSITION.csv"))
    get = lambda k: st.loc[st.item.str.contains(k, regex=False), "usd"].iloc[0]  # noqa: E731
    met = json.load(open(os.path.join(S24A, "metrics.json")))["all"]
    rows = [
        dict(target="more than 2000 profitable setups", required="> 2000",
             actual=met["wins"], met=met["wins"] > 2000),
        dict(target="at most 5 research stops", required="<= 5",
             actual=met["stops"], met=met["stops"] <= 5),
        dict(target="Step4+ below 8% of opened", required="< 8.00",
             actual=round(met["step4_pct"], 4), met=met["step4_pct"] < 8.0),
        dict(target="Step5 below 2% of opened", required="< 2.00",
             actual=round(met["step5_pct"], 4), met=met["step5_pct"] < 2.0),
        dict(target="profit preserved (completed realised)", required="> 0",
             actual=met["realized"], met=met["realized"] > 0),
        dict(target="setup-level PF", required="> 1", actual=round(met["pf"], 4),
             met=met["pf"] > 1),
    ]
    df = pd.DataFrame(rows)
    df["verdict"] = df.met.map({True: "MET", False: "NOT MET"})
    df.to_csv(os.path.join(TAB, "STAGE34_TARGET_CHECK.csv"), index=False)
    return df


def verdicts() -> pd.DataFrame:
    rows = [
        dict(id="S34-01", finding="GP 7740.35 and GL 1810.49 reproduced directly from the "
             "completed-setup ledger (2,072 setups)", class_="PROVEN",
             evidence="GP=sum(profit>0), GL=sum|profit<0|, GP-GL=5929.86, PF=4.275279"),
        dict(id="S34-02", finding="realised vs floating vs balance decomposed: 5929.86 "
             "realised + (-151.41) floating of the one open setup = 5778.45 balance",
             class_="PROVEN", evidence="STAGE34_PROFIT_DECOMPOSITION.csv"),
        dict(id="S34-03", finding="deal-level profit, commission, swap and fee cannot be "
             "separated: no Deals table in any package", class_="NEEDS_DATA",
             evidence="only OpenSwap per fill exists; sum -108.34 USD proxy"),
        dict(id="S34-04", finding="Stage-24 identity match is 2,070/2,073 = 99.855% when "
             "joined on time+direction+profit+event", class_="NEW",
             evidence="STAGE34_IDENTITY_JOIN.csv; 3 setups unmatched"),
        dict(id="S34-05", finding="the earlier '28.8% untraceable / 542 mismatches' figure "
             "was a join artefact of keying on SetupID only", class_="NEW",
             evidence="same setups match 99.855% once the time key is used"),
        dict(id="S34-06", finding="the 'worsening weighted average entry' hypothesis is "
             "REFUTED: 44/44 losers have an equal-or-better average entry", class_="NEW",
             evidence="NEGATIVE_TP_ROOT_CAUSES.csv H1"),
        dict(id="S34-07", finding="none of the 44 losers exited at the reference TP "
             "(0/44 reach 0.95 D; median tp_reach -10.71)", class_="NEW",
             evidence="H2"),
        dict(id="S34-08", finding="29/44 losers closed within 0.50 USD/oz of basket "
             "breakeven, so entry cost alone can flip them negative", class_="NEW",
             evidence="H3"),
        dict(id="S34-09", finding="swap is not the main cause: 20/44 carry negative swap, "
             "total -104.67 USD against -306.14 USD of loss", class_="NEW",
             evidence="H4"),
        dict(id="S34-10", finding="the 44 are ladder-rescued deep adverse excursions: "
             "median MAE_D 8.91 vs 1.55 for winners, MFE_D 0.043 vs 0.700",
             class_="PROVEN", evidence="H5"),
        dict(id="S34-11", finding="loss scales monotonically with ladder depth: S1 -3.31, "
             "S2 -11.16, S3 -27.43, S4 -91.78, S5 -172.46 USD", class_="PROVEN",
             evidence="H6, average volume 0.01 to 0.15 lots"),
        dict(id="S34-12", finding="deep-step audit covers all 190 setups (134 at step 4, "
             "56 at step 5), not only the 5 stops; 34 are losses worth -1362.41",
             class_="NEW", evidence="LADDER_DEEP_RISK_LEDGER.csv"),
        dict(id="S34-13", finding="risk categories overlap heavily: 20.0% zero, 35.3% one, "
             "34.2% two, 10.5% three; adverse continuation alone is 40.5%",
             class_="NEW", evidence="STAGE34_DEEP_RISK_CATEGORIES.csv"),
        dict(id="S34-14", finding="only M30_adx survives BH among pre-entry depth screens "
             "(q=0.0056, 22.17 vs 24.42), and the walk-forward gain is small",
             class_="REPEAT", evidence="STAGE34_PRE_ENTRY_DEPTH_SCREEN.csv, "
             "TEMPORAL_VALIDATION.csv"),
        dict(id="S34-15", finding="99.99% of candidates are classic regular divergences; "
             "the hidden branch is effectively unused (1 candidate)",
             class_="NEW", evidence="DIVERGENCE_GEOMETRY_AUDIT.csv"),
        dict(id="S34-16", finding="no look-ahead: FeatureAsOfTime <= DecisionTime in "
             "100.0000% of 7,637 candidates", class_="PROVEN",
             evidence="DIVERGENCE_GEOMETRY_AUDIT.csv"),
        dict(id="S34-17", finding="mid/major divergence scales cannot be evaluated: the "
             "shipped engine enables MINOR=3 only (8/5/3/2 majority)",
             class_="REPEAT", evidence="engine source L16643"),
        dict(id="S34-18", finding="per-timeframe overlap is not measurable: the candidate "
             "log is a single M5 stream, one candidate per minute", class_="NEEDS_DATA",
             evidence="max mtf_overlap = 1"),
        dict(id="S34-19", finding="Bollinger, MACD, CCI and Stochastic are recorded in no "
             "package, so they cannot be analysed", class_="NEEDS_DATA",
             evidence="MULTITIMEFRAME_RISK_ANALYSIS.csv BLOCKED rows"),
        dict(id="S34-20", finding="execution-failure accounting differs by source: 169 "
             "gate-level OPEN_REFERENCE_TRADE_FAILED, 168 in the cross-run allow table, "
             "190 EXECUTION_FAILED rows", class_="NEEDS_DATA",
             evidence="STAGE34_CANDIDATE_TRACEABILITY.csv, metrics.json"),
        dict(id="S34-21", finding="targets: 2 of 4 numeric goals met (2023 profitable, "
             "5 stops) but Step4+ 9.17% vs <8% and Step5 2.70% vs <2% both fail",
             class_="NEW", evidence="STAGE34_TARGET_CHECK.csv"),
        dict(id="S34-22", finding="no change to engine, lots, steps, TP, exits or trade "
             "management; no new backtest was run in this round", class_="CONSTRAINT",
             evidence="all work is read-only analysis of existing packages"),
    ]
    return pd.DataFrame(rows)


def required_archives() -> pd.DataFrame:
    rows = [
        dict(file="Files.z01 (Stage 24 run archive, part 1)", kind="raw backtest archive",
             sha256="0f30956c860796f73b6546cf8dcd93162e72da8aac1e37aab6b950212a5d5dee",
             bytes=None, unlocks="deal-level commission/swap/fee, per-position TP price, "
                                "order ticket state, equity curve"),
        dict(file="Files.z02", kind="raw backtest archive",
             sha256="a612af2ece7bcf7bebf5e9155a9b118753c418c87a88927d7c7a56f89b008610",
             bytes=None, unlocks="same"),
        dict(file="Files.z03", kind="raw backtest archive",
             sha256="ef1dc9022ca5b8eebcb12642a5d44042b0a1c0e517a542368b1497364ef47704",
             bytes=None, unlocks="same"),
        dict(file="Files.zip", kind="raw backtest archive",
             sha256="e7c3aabb833c77997e8bc52fce0bb2505c3ee19fce4e7e9955b43225649f7f22",
             bytes=None, unlocks="same"),
        dict(file="Files.z01 (Stage 24 CoreRisk run, part 1)", kind="raw backtest archive",
             sha256="55d88087d4383c1a2ef1b3bf808cf4d5f693a3cf87dec93e331269a6f9c234ca",
             bytes=52428800, unlocks="counterfactual verification of the 33 vetoed signals"),
        dict(file="Files.z02", kind="raw backtest archive",
             sha256="981c101eec91f2506169864d52d76adf92fd57e120c73e84bdef8509c4b4ee96",
             bytes=52428800, unlocks="same"),
        dict(file="Files.z03", kind="raw backtest archive",
             sha256="72ff5d5a0110b630257f3e41c2cff6fb047f59cabd2094ae9e9ae020d5c9a7ca",
             bytes=52428800, unlocks="same"),
        dict(file="Files.zip", kind="raw backtest archive",
             sha256="95fc33336a65a3fb7f2991cdc81420a92713a4b685bcde4da5597808d74a25eb",
             bytes=13305085, unlocks="same"),
        dict(file="MT5 backtest report (HTML) for the Stage 24 run", kind="broker report",
             sha256="NOT PUBLISHED", bytes=None,
             unlocks="equity DD 661.24, balance DD 619.92, margin level, leg-level PF 1.96"),
        dict(file="MT5 Deals table export", kind="deal log", sha256="NOT PUBLISHED",
             bytes=None, unlocks="commission, swap, fee per deal and the true exit price"),
        dict(file="MT5 Orders/Positions export", kind="order log", sha256="NOT PUBLISHED",
             bytes=None, unlocks="per-position TP price and order state for the 44 setups"),
        dict(file="phase5_rec.csv full candidate log", kind="derived log",
             sha256="REGENERABLE from the repo ZIPs by research/scripts/01-12", bytes=None,
             unlocks="pivot-level geometry (already used here)"),
    ]
    return pd.DataFrame(rows)


def workbook() -> None:
    os.makedirs(os.path.dirname(XL), exist_ok=True)
    sheets = {
        "00_readme": pd.DataFrame([
            dict(item="workbook", value="Stage 34 — Integrated Divergence & Ladder Risk Forensics"),
            dict(item="baseline", value="Stage 24 frozen reference: 2073 opened / 2072 completed / "
                                       "2023 profitable / 5 stops / 5929.86 realised / PF 4.275"),
            dict(item="rule", value="no change to engine, lots, steps, TP, exits or trade "
                                     "management; no new backtest"),
            dict(item="blocked", value="commission / swap / fee / true TP price / equity curve "
                                        "need the raw MT5 archives listed in 12_required_archives"),
        ]),
        "01_profit_decomposition": pd.read_csv(os.path.join(
            TAB, "STAGE34_PROFIT_DECOMPOSITION.csv")),
        "02_identity_join": pd.read_csv(os.path.join(TAB, "STAGE34_IDENTITY_JOIN.csv")),
        "03_negative_tp_44": pd.read_csv(os.path.join(TAB, "NEGATIVE_TP_44_LEDGER.csv")),
        "04_negative_tp_fills": pd.read_csv(os.path.join(TAB, "NEGATIVE_TP_44_FILLS.csv")),
        "05_root_causes": pd.read_csv(os.path.join(TAB, "NEGATIVE_TP_ROOT_CAUSES.csv")),
        "06_matched_controls": pd.read_csv(os.path.join(
            TAB, "NEGATIVE_TP_44_MATCHED_CONTROLS.csv")),
        "07_deep_risk_ledger": pd.read_csv(os.path.join(
            TAB, "LADDER_DEEP_RISK_LEDGER.csv")),
        "08_deep_risk_categories": pd.read_csv(os.path.join(
            TAB, "STAGE34_DEEP_RISK_CATEGORIES.csv")),
        "09_preentry_depth_screen": pd.read_csv(os.path.join(
            TAB, "STAGE34_PRE_ENTRY_DEPTH_SCREEN.csv")),
        "10_divergence_geometry": pd.read_csv(os.path.join(
            TAB, "DIVERGENCE_GEOMETRY_AUDIT.csv")),
        "11_candidate_traceability": pd.read_csv(os.path.join(
            TAB, "STAGE34_CANDIDATE_TRACEABILITY.csv")),
        "12_mtf_indicators": pd.read_csv(os.path.join(TAB, "MULTITIMEFRAME_RISK_ANALYSIS.csv")),
        "13_temporal_validation": pd.read_csv(os.path.join(TAB, "TEMPORAL_VALIDATION.csv")),
        "14_target_check": pd.read_csv(os.path.join(TAB, "STAGE34_TARGET_CHECK.csv")),
        "15_verdicts": pd.read_csv(os.path.join(TAB, "STAGE34_VERDICTS.csv")),
        "16_required_archives": pd.read_csv(os.path.join(
            TAB, "REQUIRED_RAW_ARCHIVES_SHA256.csv")),
    }
    with pd.ExcelWriter(XL, engine="openpyxl") as xl:
        for name, df in sheets.items():
            df.to_excel(xl, sheet_name=name[:31], index=False)
    print(f"  wrote {os.path.relpath(XL, REPO)}  sheets={len(sheets)}")


def main() -> None:
    print("== targets ==")
    print(targets().to_string(index=False))
    v = verdicts()
    v.to_csv(os.path.join(TAB, "STAGE34_VERDICTS.csv"), index=False)
    print(f"\n== verdicts: {len(v)} rows ==")
    print(v.groupby("class_").size().to_string())
    a = required_archives()
    a.to_csv(os.path.join(TAB, "REQUIRED_RAW_ARCHIVES_SHA256.csv"), index=False)
    print(f"\n== required archives: {len(a)} rows ==")
    workbook()


if __name__ == "__main__":
    main()
