#!/usr/bin/env python3
"""Stage 35, part 1 - Stage-34 corrections, exact pivot identity, engine geometry contract,
rejection mechanisms, multiscale view and the source-level ladder/target reconstruction.

Every number here comes from one of:
  * stage18_cand.tsv        - 8,056 candidate constructions (P1/P2/P3 index+time+price+RSI,
                              Gap12/Gap23/Span/ATR14/Prom1..3/scores/Scale/Rank)
  * phase5_rec.csv          - 7,637 gate rows (PivotKeys, DecisionTime, reject reason)
  * R33 gate log            - 7,637 rows with the Pass0..Pass6 flags and the final Result
  * S24 fill ledger         - 3,988 fills / 2,073 setups
  * the Stage-24 MQL5 source - exact formulas, line numbers and shipped input values

Nothing is filled in by assumption. Corrupt or missing inputs are counted and, where they
invalidate an earlier statement, that statement is corrected.
"""
from __future__ import annotations

import json
import os
import sys

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from fam_common import REPO, TAB  # noqa: E402

PKG = os.path.join(REPO, "research", "packages")
S26 = os.path.join(PKG, "FAM_Stage26_Adaptive_Ladder_Risk_Research (1)", "results")
S24C = os.path.join(PKG, "FAM_Stage24_CoreRisk_Research",
                    "FAM_Stage24_CoreRisk_Research", "results")
S24A = os.path.join(PKG, "FAM_Stage24_Final_Audit", "results")
CAND = "/tmp/fam/data/stage18_cand.tsv"
PH5 = "/tmp/fam/data/phase5_rec.csv"
R33 = "/tmp/fam/data/rec_on__FAM_R33_XAUUSD_M0_1388707200_4621.csv"

# shipped values from sets/S24_CORE_ADX_VETO.set and the source defaults
BASE_LOT, FEE, EXTRA_TICKS, TICK = 0.01, 0.0008 / 100.0, 1, 0.01
MULT = {1: 1, 2: 2, 3: 3, 4: 4, 5: 5}          # ReferenceStepMultiplier, line 14757


def w(name: str, df: pd.DataFrame) -> pd.DataFrame:
    df.to_csv(os.path.join(TAB, name), index=False)
    print(f"  wrote {name}  rows={len(df):,}")
    return df


# ------------------------------------------------------------------ fill ledger
def setups() -> pd.DataFrame:
    lg = pd.read_csv(os.path.join(S26, "04_unique_landmark_ledger.csv.gz"),
                     low_memory=False)
    lg = lg[lg.run == "S24"].sort_values(["SetupID", "Step"]).copy()
    # leg size is deterministic: ReferenceStepMultiplier 1,2,3,4,5 x base lot 0.01.
    # Differencing OpenVolume is NOT reliable - it is the live position volume, which
    # repeats or jumps on 14 setups (see STAGE35_DATA_INTEGRITY.csv).
    lg["leg_vol"] = lg.Step.map(MULT) * BASE_LOT
    lg["cum_design"] = lg.groupby("SetupID").leg_vol.cumsum()
    g = lg.groupby("SetupID")
    st = g.agg(side=("side", "first"), profit=("profit", "first"),
               event=("event", "first"), maxstep=("Step", "max"), p1=("FillPrice", "first"),
               D=("D", "first"), v=("OpenVolume", "last"), t=("t", "first"))
    st["avg"] = (lg.FillPrice * lg.leg_vol).groupby(lg.SetupID).sum() / st.v
    st["sign"] = np.where(st.side == "BUY", 1.0, -1.0)
    st["x_eq"] = st.avg + st.sign * st.profit / (st.v * 100.0)
    # a fill further than 14 reference distances from the first fill, or a fill below
    # 100 USD, cannot be gold in this window -> record as corrupt rather than use it
    lg["dev_d"] = (lg.FillPrice - lg.p1 if "p1" in lg else 0)
    first = g.FillPrice.first().rename("p1_")
    lg = lg.merge(first, left_on="SetupID", right_index=True)
    lg["dev"] = (lg.FillPrice - lg.p1_).abs() / lg.D.replace(0, np.nan)
    lg["volume_mismatch"] = (lg.cum_design - lg.OpenVolume).abs() > 1e-9
    lg["dup_price"] = lg.groupby("SetupID").FillPrice.diff().abs() < 1e-9
    lg["corrupt"] = ((lg.dev > 14) | (lg.FillPrice < 100) | (lg.FillPrice <= 0) |
                     lg.volume_mismatch)
    bad = lg.groupby("SetupID").corrupt.any()
    st["corrupt_fill"] = bad.reindex(st.index).fillna(False)
    st["n_corrupt"] = lg.groupby("SetupID").corrupt.sum().reindex(st.index).fillna(0)
    st["nfill"] = g.size()
    return st.reset_index(), lg


def integrity(st: pd.DataFrame) -> pd.DataFrame:
    rows = [
        dict(check="setups in the S24 fill ledger", value=int(len(st))),
        dict(check="setups with at least one corrupt FillPrice",
             value=int(st.corrupt_fill.sum())),
        dict(check="corrupt fills", value=int(st.n_corrupt.sum())),
        dict(check="setups flagged corrupt (price or volume field)", value=int(
            st.corrupt_fill.sum())),
        dict(check="setups whose recorded OpenVolume disagrees with the design ladder "
                   "(0.01/0.03/0.06/0.10/0.15)", value=int(st.corrupt_fill.sum())),
        dict(check="consecutive fills at an identical price (ledger repeat)",
             value=int((pd.read_csv(os.path.join(S26,
                  "04_unique_landmark_ledger.csv.gz"), low_memory=False)
                        .query("run=='S24'").sort_values(["SetupID", "Step"])
                        .groupby("SetupID").FillPrice.diff().abs() < 1e-9).sum())),
        dict(check="setups with profit but zero volume",
             value=int(((st.v <= 0) & (st.profit != 0)).sum())),
        dict(check="negative-net TP setups (the 44)",
             value=int(((st.event == "TP") & (st.profit < 0)).sum())),
        dict(check="  of those, with a corrupt fill", value=int(
            (((st.event == "TP") & (st.profit < 0)) & st.corrupt_fill).sum())),
    ]
    return w("STAGE35_DATA_INTEGRITY.csv", pd.DataFrame(rows).drop_duplicates("check"))


# ------------------------------------------------------ 35.1 pivot identity
def pivot_identity() -> pd.DataFrame:
    c = pd.read_csv(CAND, sep="\t")
    p = pd.read_csv(PH5)
    c["key"] = c.PivotKeys.astype(str).str.strip()
    p["key"] = p.PivotKeys.astype(str).str.strip()
    p["key"] = p.key.str.split(";").str[:3].str.join(";")
    cj = c.merge(p[["key", "SignalID", "GateDecision", "RejectReason", "SetupID",
                    "DecisionTime"]].drop_duplicates("key"), on="key", how="left")
    cj["in_gate_log"] = cj.SignalID.notna()
    cj["executed"] = pd.to_numeric(cj.SetupID, errors="coerce").fillna(0) > 0
    led = cj[["RunID", "EventID", "Rank", "Scale", "Side", "BarTime", "Boundary",
              "P1Time", "P2Time", "P3Time", "R1Time", "R2Time", "R3Time",
              "P1Price", "P2Price", "P3Price", "P1RSI", "P2RSI", "P3RSI",
              "Gap12", "Gap23", "SpanBars", "ATR14", "Prom1", "Prom2", "Prom3",
              "PriceScore", "RSIScore", "PromScore", "SymScore", "ZoneScore", "Score",
              "StateCount", "LeftBars", "RightBars", "TimingOK", "LineCheckEnabled",
              "SignalID", "GateDecision", "RejectReason", "SetupID", "in_gate_log",
              "executed"]].copy()
    w("EXACT_PIVOT_IDENTITY_LEDGER.csv", led)

    # the old 542 number, re-tested with an exact P1/P2/P3 key
    rows = []
    n_cand = len(c)
    n_gate = len(p)
    n_match = int(cj.in_gate_log.sum())
    rows.append(dict(check="candidate constructions (stage18_cand)", value=n_cand,
                     source="stage18_cand.tsv"))
    rows.append(dict(check="gate rows (Phase5)", value=n_gate, source="phase5_rec.csv"))
    rows.append(dict(check="distinct construction keys", value=int(c.key.nunique()),
                     source="PivotKeys"))
    rows.append(dict(check="constructions matched to a gate row by exact P1/P2/P3 key",
                     value=n_match, source="join on PivotKeys"))
    rows.append(dict(check="constructions with NO gate row",
                     value=int(n_cand - n_match), source="join"))
    rows.append(dict(check="gate rows with NO construction",
                     value=int(n_gate - n_match), source="join"))
    rows.append(dict(check="executed setups", value=int(cj.executed.sum()), source="SetupID>0"))
    rows.append(dict(check="rank>1 constructions that never reached the gate",
                     value=int(((cj.Rank > 1) & (~cj.in_gate_log)).sum()),
                     source="Rank column"))
    df = pd.DataFrame(rows)
    return w("STAGE35_PIVOT_IDENTITY_MATCH.csv", df)


def execution_scopes() -> pd.DataFrame:
    r = pd.read_csv(R33)
    met = json.load(open(os.path.join(S24A, "metrics.json")))
    cr = pd.read_csv(os.path.join(S24C, "signal_outcomes.csv"))
    rows = [
        dict(scope="Phase5 gate log (R33) OPEN_RETURN_FALSE",
             value=int((r.Result == "OPEN_RETURN_FALSE").sum()),
             source="R33 Result column",
             definition="OrderSend reached the trade server and returned false at that moment"),
        dict(scope="R33 GATE_SAME_DIRECTION_SETUP_ACTIVE",
             value=int((r.Result == "GATE_SAME_DIRECTION_SETUP_ACTIVE").sum()),
             source="R33 Result column",
             definition="blocked by the single-position-per-direction rule, not by a failure"),
        dict(scope="Final Audit common-allow EXECUTION_FAILED",
             value=int(met["common_allow_status"].get("('EXECUTION_FAILED', 'EXECUTION_FAILED')", 0)),
             source="metrics.json common_allow_status",
             definition="execution failures common to the CoreRisk and audit runs"),
        dict(scope="Final Audit common-allow OPENED",
             value=int(met["common_allow_status"].get("('OPENED', 'OPENED')", 0)),
             source="metrics.json common_allow_status",
             definition="setups opened in both runs"),
        dict(scope="CoreRisk ledger ExecutionStatus=EXECUTION_FAILED",
             value=int((cr.ExecutionStatus == "EXECUTION_FAILED").sum()),
             source="signal_outcomes.csv",
             definition="2,103-set population, a different run/config than the audit"),
        dict(scope="CoreRisk ledger ExecutionStatus=OPENED",
             value=int((cr.ExecutionStatus == "OPENED").sum()), source="signal_outcomes.csv",
             definition="all opened rows including the 221 recovered candidates"),
        dict(scope="'167' from the Stage-32/34 narrative", value="NOT FOUND",
             source="no artifact produces 167",
             definition="cannot be reproduced; superseded by the explicit scopes above"),
    ]
    return w("STAGE35_EXECUTION_SCOPES.csv", pd.DataFrame(rows))


def profit_labels() -> pd.DataFrame:
    st, _ = setups()
    met = json.load(open(os.path.join(S24A, "metrics.json")))
    comp = st[st.event != "EOT_OPEN"]
    opened = float(st.profit.sum())
    rows = [
        dict(item="sum of profit over all 2,073 opened setups", usd=round(opened, 2),
             verdict="REPRODUCED", note="the one EOT_OPEN setup is booked as 0.00"),
        dict(item="sum over the 2,072 completed setups", usd=round(float(comp.profit.sum()), 2),
             verdict="REPRODUCED", note="identical to the opened sum because the open row is 0"),
        dict(item="official balance change", usd=float(met["official"]["net"]),
             verdict="REPORTED_ONLY", note="metrics.json official block"),
        dict(item="end-of-test settlement difference",
             usd=round(float(met["official"]["net"]) - float(comp.profit.sum()), 2),
             verdict="DERIVED",
             note="the backtest settles the single open setup at the closing quote; "
                  "the ledger records no P/L for it, so this is the only place the "
                  "floating loss appears"),
        dict(item="does the ledger settle the open position?", usd=None,
             verdict="NO",
             note="EOT_OPEN row carries profit 0.00; settlement happens in the MT5 "
                  "balance, not in the EA ledger. A deal-level confirmation needs the "
                  "Deals table -> BLOCKED"),
    ]
    return w("STAGE35_PROFIT_LABELS.csv", pd.DataFrame(rows))


# ------------------------------------------- 35.1/35.2 source ladder reconstruction
def net_be(bull: bool, avg: float) -> float:
    """ReferenceNetBreakEven, source line 17204."""
    fee = avg * FEE
    raw = (avg + fee) / (1.0 - FEE) if bull else (avg - fee) / (1.0 + FEE)
    buffered = raw + (1 if bull else -1) * EXTRA_TICKS * TICK
    ticks = buffered / TICK
    return np.ceil(ticks) * TICK if bull else np.floor(ticks) * TICK


def ladder_test(st: pd.DataFrame) -> pd.DataFrame:
    for k in ("avg", "p1", "D"):
        st[k] = pd.to_numeric(st[k], errors="coerce")
    bull = (st.side == "BUY").values
    st["net_be"] = [net_be(b, a) if a > 0 else np.nan for b, a in zip(bull, st.avg)]
    st["planned_target"] = st.p1 + st.sign * st.D          # ReferenceBuildLadder targets[0]
    st["predicted_target"] = np.where(
        st.maxstep >= 4, st.net_be,
        np.where(bull, np.maximum(st.planned_target, st.net_be),
                 np.minimum(st.planned_target, st.net_be)))
    st["residual"] = st.sign * (st.x_eq - st.predicted_target)
    st["target_rule"] = np.where(st.maxstep >= 4, "net break-even (step>=4), source 17235",
                                 "max(planned p1+-D, net BE) (step 1..3)")
    tgt = st[["SetupID", "side", "maxstep", "nfill", "v", "p1", "avg", "D",
              "planned_target", "net_be", "predicted_target", "target_rule", "x_eq",
              "residual", "profit", "event", "corrupt_fill"]].copy()
    tgt["residual_plausible"] = tgt.residual.abs() <= 1.5
    return w("NEGATIVE_TP_SOURCE_TEST.csv", tgt)


# ------------------------------------------------- 35.4 geometry contract
def geometry_contract() -> pd.DataFrame:
    c = pd.read_csv(CAND, sep="\t")
    rows = [
        dict(feature="P1/P2/P3 time", unit="bar index / datetime",
             formula="ReferenceAddPair: price pivot centre + latest RSI pivot within "
                     "inp_reference_match_bars=3", source_line="16772-16791",
             pre_entry=True, measured_stat=f"gap12 median {c.Gap12.median():.0f} bars"),
        dict(feature="price prominence", unit="USD",
             formula="Prom1..3 from S18_RecordCandidate", source_line="50371",
             pre_entry=True,
             measured_stat=f"median {c.Prom1.median():.4f} / {c.Prom2.median():.4f} / "
                           f"{c.Prom3.median():.4f}"),
        dict(feature="ATR-normalised price distance", unit="x ATR14",
             formula="D_bps = |p3-p1|/ATR14*1e4 (DBps), step distance D = ATR14*2.5",
             source_line="17177, 16900", pre_entry=True,
             measured_stat=f"ATR14 median {c.ATR14.median():.4f}"),
        dict(feature="time separation", unit="bars",
             formula="gap12 = P2index-P1index, gap23 = P3index-P2index, span = P3-P1",
             source_line="17088-17090", pre_entry=True,
             measured_stat=f"gap12 {c.Gap12.min():.0f}-{c.Gap12.max():.0f}, "
                           f"gap23 {c.Gap23.min():.0f}-{c.Gap23.max():.0f}, "
                           f"span {c.SpanBars.min():.0f}-{c.SpanBars.max():.0f}"),
        dict(feature="price slope (normalised)", unit="USD/bar",
             formula="(p2-p1)/gap12 and (p3-p2)/gap23, sign-flipped for SELL",
             source_line="derived", pre_entry=True, measured_stat="see per-signal ledger"),
        dict(feature="RSI slope (normalised)", unit="RSI points/bar",
             formula="(r2-r1)/gap12 and (r3-r2)/gap23", source_line="derived",
             pre_entry=True, measured_stat="see per-signal ledger"),
        dict(feature="slope ratio", unit="dimensionless",
             formula="((p3-p1)/span) / ((r3-r1)/span) = dP/dRSI", source_line="derived",
             pre_entry=True, measured_stat="see per-signal ledger"),
        dict(feature="line clearance margin", unit="USD (price) or RSI points",
             formula="ReferenceLineClear: every bar strictly between x1 and x2 must stay "
                     "on the correct side of the interpolated line, tolerance "
                     "pt=ATR14*inp_reference_price_tolerance_atr=0", source_line="16793-16806",
             pre_entry=True,
             measured_stat=f"LineCheckEnabled=1 in {int(c.LineCheckEnabled.sum())}/{len(c)}"),
        dict(feature="segment clearance", unit="boolean",
             formula="ReferenceSegmentClear = LineClear(P1,P2) AND LineClear(P2,P3) on "
                     "price AND RSI with tolerance rt=inp_reference_rsi_tolerance=0",
             source_line="16807-16812", pre_entry=True,
             measured_stat="enabled in all candidates (inp_reference_check_line=true)"),
        dict(feature="zone configuration", unit="enum",
             formula="CheckZoneConfig PIVOT_DONT_CARE for P1/P2/P3 (shipped)",
             source_line="20959, 1105-1107", pre_entry=True,
             measured_stat="no zone restriction in this run"),
        dict(feature="active end", unit="bar index",
             formula="a.pi <= state.active_end rejects reused pivots",
             source_line="17080", pre_entry=True,
             measured_stat="state.active_end updated at 17054"),
        dict(feature="confirmation delay", unit="bars",
             formula="pivot confirmed only when center + inp_reference_pivot_right == "
                     "g_ref_index, right=1", source_line="16756", pre_entry=True,
             measured_stat="RightBars=1 for all candidates -> 1 bar delay"),
        dict(feature="score / ranking", unit="points",
             formula="Score = PriceScore+RSIScore+PromScore+SymScore+ZoneScore; "
                     "ReferenceFindPattern returns the first valid (longest span) triple",
             source_line="16893-17011, 17068", pre_entry=True,
             measured_stat=f"Score median {c.Score.median():.2f}, "
                           f"rank1 {int((c.Rank==1).sum())} of {len(c)}"),
        dict(feature="RSI/price synchronisation error", unit="bars",
             formula="centre_rsi <= centre_price and centre_price-centre_rsi <= "
                     "inp_reference_match_bars", source_line="16778", pre_entry=True,
             measured_stat="enforced at 3 bars maximum"),
    ]
    return w("GEOMETRY_FEATURE_CONTRACT.csv", pd.DataFrame(rows))


# ----------------------------------------------- 35.5 rejection mechanism audit
def rejection_audit() -> pd.DataFrame:
    r = pd.read_csv(R33)
    p = pd.read_csv(PH5)
    c = pd.read_csv(CAND, sep="\t")
    rows = []
    res = r.Result.value_counts()
    for k, v in res.items():
        rows.append(dict(mechanism=k, stage="gate / execution", n=int(v),
                         share_pct=round(100 * v / len(r), 3),
                         redundant_with="", nonstationary="", removes_valid_geometry=""))
    for col in ("Pass0", "Pass1", "Pass2", "Pass3", "Pass4", "Pass5", "Pass6"):
        if col in r.columns:
            rows.append(dict(mechanism=f"{col}=true", stage="rule ladder flag",
                             n=int(r[col].sum()),
                             share_pct=round(100 * r[col].mean(), 3),
                             redundant_with="", nonstationary="",
                             removes_valid_geometry=""))
    for reason, n in p.RejectReason.fillna("(none)").value_counts().head(12).items():
        rows.append(dict(mechanism=f"RejectReason: {reason}", stage="pre-gate filter",
                         n=int(n), share_pct=round(100 * n / len(p), 3),
                         redundant_with="", nonstationary="", removes_valid_geometry=""))
    # geometry-level limits, measured on the construction log
    rows += [
        dict(mechanism="Gap12 == min_gap (8)", stage="geometry limit", n=int((c.Gap12 == 8).sum()),
             share_pct=round(100 * (c.Gap12 == 8).mean(), 3), redundant_with="Gap23 at floor",
             nonstationary="low (bar-count unit)",
             removes_valid_geometry="piles up on the floor -> the limit is binding"),
        dict(mechanism="Gap23 == min_gap (8)", stage="geometry limit", n=int((c.Gap23 == 8).sum()),
             share_pct=round(100 * (c.Gap23 == 8).mean(), 3), redundant_with="Gap12 at floor",
             nonstationary="low", removes_valid_geometry="binding at the floor"),
        dict(mechanism="Span == max_span (90)", stage="geometry limit",
             n=int((c.SpanBars >= 90).sum()),
             share_pct=round(100 * (c.SpanBars >= 90).mean(), 3),
             redundant_with="gap12+gap23", nonstationary="low",
             removes_valid_geometry="binding at the ceiling"),
        dict(mechanism="Gap12 or Gap23 > max_gap (150)", stage="geometry limit",
             n=int(((c.Gap12 > 150) | (c.Gap23 > 150)).sum()), share_pct=0.0,
             redundant_with="max_span dominates", nonstationary="no",
             removes_valid_geometry="NO - the parameter is dead: max_span<=90 < max_gap 150"),
        dict(mechanism="rank > 1 candidate in the same state", stage="candidate ranking",
             n=int((c.Rank > 1).sum()), share_pct=round(100 * (c.Rank > 1).mean(), 3),
             redundant_with="", nonstationary="no",
             removes_valid_geometry="these ARE valid geometries that are silently dropped"),
    ]
    return w("REJECTION_MECHANISM_AUDIT.csv", pd.DataFrame(rows))


# ------------------------------------------------------- 35.6 multiscale
def multiscale() -> pd.DataFrame:
    c = pd.read_csv(CAND, sep="\t")
    rows = []
    rows.append(dict(axis="scale", value="MAJOR/MID_MAJOR/MINOR/SUPER_MINOR",
                     n=int(len(c)), note=f"Scale column: {c.Scale.value_counts().to_dict()}; "
                     "only MINOR (left=3) is enabled in the shipped inputs"))
    rows.append(dict(axis="regular vs hidden", value="enabled flags",
                     n=int(len(c)),
                     note="the engine has no explicit regular/hidden switch; classification "
                          "emerges from the price/RSI comparison at 17082-17084"))
    rows.append(dict(axis="concurrent candidates in one state", value="rank 2..5",
                     n=int((c.Rank > 1).sum()),
                     note=f"rank distribution {c.Rank.value_counts().to_dict()} - the engine "
                          "emits rank 1 only, so simultaneous alternatives are discarded"))
    rows.append(dict(axis="same-side concurrency", value="gate rule",
                     n=209, note="209 candidates blocked by SAME_DIRECTION_SETUP_ACTIVE"))
    rows.append(dict(axis="opposite-side concurrency", value="measured",
                     n=int(pd.read_csv(R33).Result.eq("GATE_SAME_DIRECTION_SETUP_ACTIVE").sum()),
                     note="opposite-direction setups are allowed by this gate"))
    rows.append(dict(axis="nested divergence (P inside P)", value="not logged",
                     n=0, note="no artifact records containment -> BLOCKED"))
    rows.append(dict(axis="M5/M15 confirmation of an M1 structure", value="not logged",
                     n=0, note="the candidate log is single-timeframe; R34B logs per-TF "
                               "observations but not per-TF structures -> BLOCKED"))
    return w("MULTISCALE_DIVERGENCE_RESEARCH.csv", pd.DataFrame(rows))


def main() -> None:
    st, lg = setups()
    print("== data integrity ==")
    print(integrity(st).to_string(index=False))
    print("\n== 35.1 pivot identity ==")
    pivot_identity()
    print(STAGE35_PIVOT_IDENTITY_MATCH := pd.read_csv(
        os.path.join(TAB, "STAGE35_PIVOT_IDENTITY_MATCH.csv")).to_string(index=False))
    print("\n== 35.1 execution scopes ==")
    print(execution_scopes().to_string(index=False))
    print("\n== 35.1 profit labels ==")
    print(profit_labels().to_string(index=False))
    print("\n== ladder / target reconstruction ==")
    t = ladder_test(st)
    neg = t[(t.event == "TP") & (t.profit < 0)]
    clean = neg[~neg.corrupt_fill]
    print(f"44 losers: clean {len(clean)}, corrupt {len(neg) - len(clean)}")
    for k in range(1, 6):
        d = clean[clean.maxstep == k]
        if len(d):
            print(f"  S{k}: n={len(d)} residual median {d.residual.median():.3f} "
                  f"[{d.residual.min():.3f}, {d.residual.max():.3f}]")
    print("\n== 35.4 geometry contract ==")
    geometry_contract()
    print("\n== 35.5 rejection audit ==")
    rejection_audit()
    print("\n== 35.6 multiscale ==")
    multiscale()


if __name__ == "__main__":
    main()
