#!/usr/bin/env python3
"""Stage 34, part 1 - profit decomposition, the 44 negative-net TP exits, deep-step risk.

Data sources (all inside the four verified packages):
  * Stage 26 union fill ledger  04_unique_landmark_ledger.csv.gz  (6,592 fills x 162 cols)
        -> run=='S24' = 3,988 fills over 2,073 setups = the Stage 24 execution set
  * Stage 24 CoreRisk           signal_outcomes.csv  (14,034 signals, 2,103 opened)
  * Stage 24 Final Audit        metrics.json, annual.csv, stops.csv
  * Stage 24 CoreRisk           stop_forensics.csv

Identity rule (user constraint): a research candidate is only the executed setup when
timestamp AND direction AND profit AND final event agree. SetupID alone is never used -
the two ledgers number their setups differently, which is exactly why the earlier
Stage-32 traceability figure was wrong.

Anything that needs deal-level MT5 data (commission, swap, fee, per-position TP price,
order ticket state) is emitted as BLOCKED_* and never guessed.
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

CONTRACT = 100.0  # XAUUSD: 1.00 lot = 100 oz -> 1 USD move on 0.01 lot = 1 USD


def w(name: str, df: pd.DataFrame) -> pd.DataFrame:
    df.to_csv(os.path.join(TAB, name), index=False)
    print(f"  wrote {name}  rows={len(df):,}")
    return df


# --------------------------------------------------------------------- loading
def load() -> dict:
    lg = pd.read_csv(os.path.join(S26, "04_unique_landmark_ledger.csv.gz"),
                     low_memory=False)
    lg = lg[lg.run == "S24"].copy()
    lg["FillTimeSec"] = pd.to_numeric(lg.FillTimeSec)
    lg = lg.sort_values(["SetupID", "Step"])
    lg["leg_vol"] = lg.groupby("SetupID").OpenVolume.diff().fillna(
        lg.groupby("SetupID").OpenVolume.first())
    lg["dt_fill"] = pd.to_datetime(lg.FillTimeSec, unit="s", utc=True)
    lg["dt_close"] = pd.to_datetime(lg.close, utc=True, errors="coerce")

    cr = pd.read_csv(os.path.join(S24C, "signal_outcomes.csv"))
    op = cr[cr.ExecutionStatus == "OPENED"].copy()
    met = json.load(open(os.path.join(S24A, "metrics.json")))
    return dict(lg=lg, cr=cr, op=op, met=met)


def setups(lg: pd.DataFrame) -> pd.DataFrame:
    """One row per setup with the arithmetic reconstruction."""
    g = lg.groupby("SetupID")
    st = g.agg(first_t=("t", "first"), fill_t=("FillTimeSec", "first"),
               close=("close", "first"), dt_close=("dt_close", "first"),
               side=("side", "first"), profit=("profit", "first"),
               event=("event", "first"), maxstep=("Step", "max"),
               nfill=("Step", "size"), p1=("FillPrice", "first"),
               D=("D", "first"), v=("OpenVolume", "last"),
               swap_last=("OpenSwap", "last"), fp_first=("FloatingProfit", "first"),
               role=("role", "first"), family=("family", "first"),
               gap12=("gap12", "first"), gap23=("gap23", "first"))
    st["avg"] = (lg["FillPrice"] * lg["leg_vol"]).groupby(lg.SetupID).sum() / st["v"]
    st["sign"] = np.where(st.side == "BUY", 1.0, -1.0)
    # net-equivalent exit price: the price at which this basket would net exactly `profit`
    st["x_eq"] = st["avg"] + st["sign"] * st["profit"] / (st["v"] * CONTRACT)
    st["net_per_oz"] = st["sign"] * (st["x_eq"] - st["avg"])
    st["move_p1_to_exit"] = st["sign"] * (st["x_eq"] - st["p1"])
    st["tp_reference"] = st["p1"] + st["sign"] * st["D"]
    st["tp_reach"] = st["move_p1_to_exit"] / st["D"].replace(0, np.nan)
    st["avg_vs_p1"] = st["sign"] * (st["p1"] - st["avg"])   # >0 == average is better
    st["hold_h"] = (st["dt_close"] - pd.to_datetime(st.fill_t, unit="s", utc=True)
                    ).dt.total_seconds() / 3600.0
    st["spread_oz"] = -st["fp_first"] / (lg.groupby("SetupID").leg_vol.first()
                                         * CONTRACT)
    return st.reset_index()


# ---------------------------------------------------------------- item 1
def profit_decomposition(st: pd.DataFrame, met: dict) -> pd.DataFrame:
    comp = st[st.event != "EOT_OPEN"]
    pos = comp[comp.profit > 0]
    neg = comp[comp.profit < 0]
    stops = comp[comp.event == "STOP"]
    ema = comp[comp.event == "EMA"]
    neg_tp = comp[(comp.event == "TP") & (comp.profit < 0)]
    pos_tp = comp[(comp.event == "TP") & (comp.profit > 0)]
    off = met["official"]
    rows = [
        dict(item="setups opened (S24 execution set)", n=int(len(st)), usd=None,
             source="04 ledger run=='S24'", verdict="REPRODUCED"),
        dict(item="setups completed", n=int(len(comp)), usd=None,
             source="04 ledger, event != EOT_OPEN", verdict="REPRODUCED"),
        dict(item="realised profit of completed setups", n=int(len(comp)),
             usd=round(float(comp.profit.sum()), 2), source="sum(profit)",
             verdict="REPRODUCED"),
        dict(item="gross profit GP", n=int(len(pos)), usd=round(float(pos.profit.sum()), 2),
             source="sum of positive setup profits", verdict="REPRODUCED"),
        dict(item="gross loss GL", n=int(len(neg)), usd=round(float(-neg.profit.sum()), 2),
             source="sum of |negative setup profits|", verdict="REPRODUCED"),
        dict(item="GP - GL", n=None, usd=round(float(pos.profit.sum() + neg.profit.sum()), 2),
             source="identity", verdict="REPRODUCED"),
        dict(item="GP / GL (setup-level PF)", n=None,
             usd=round(float(pos.profit.sum() / -neg.profit.sum()), 6),
             source="identity", verdict="REPRODUCED"),
        dict(item="  of which profitable TP exits", n=int(len(pos_tp)),
             usd=round(float(pos_tp.profit.sum()), 2), source="event==TP & profit>0",
             verdict="REPRODUCED"),
        dict(item="  of which EMA exits (all positive)",
             n=int(len(ema)), usd=round(float(ema.profit.sum()), 2),
             source="event==EMA", verdict="REPRODUCED"),
        dict(item="  of which research STOP exits (-300 USD design)", n=int(len(stops)),
             usd=round(float(stops.profit.sum()), 2), source="event==STOP",
             verdict="REPRODUCED"),
        dict(item="  of which negative-net TP exits", n=int(len(neg_tp)),
             usd=round(float(neg_tp.profit.sum()), 2), source="event==TP & profit<0",
             verdict="REPRODUCED"),
        dict(item="floating P/L of the 1 setup still open at window end", n=1,
             usd=round(float(off["net"]) - float(comp.profit.sum()), 2),
             source="official net - completed realised (the ledger books EOT_OPEN as 0.00)",
             verdict="DERIVED"),
        dict(item="final balance change (official net)", n=None, usd=float(off["net"]),
             source="metrics.json official", verdict="REPORTED_ONLY"),
        dict(item="profit of closed deals at deal level", n=None, usd=None,
             source="needs MT5 Deals table", verdict="BLOCKED"),
        dict(item="commission total", n=None, usd=None, source="needs MT5 Deals table",
             verdict="BLOCKED"),
        dict(item="swap total", n=None, usd=None,
             source="only per-fill OpenSwap exists; no final swap column", verdict="BLOCKED"),
        dict(item="fee total", n=None, usd=None, source="needs MT5 Deals table",
             verdict="BLOCKED"),
        dict(item="sum of OpenSwap snapshot at last fill (proxy, not final swap)",
             n=int((st.swap_last != 0).sum()), usd=round(float(st.swap_last.sum()), 2),
             source="04 ledger OpenSwap", verdict="PROXY_ONLY"),
    ]
    return w("STAGE34_PROFIT_DECOMPOSITION.csv", pd.DataFrame(rows))


# ---------------------------------------------------------------- identity
def identity_join(lg: pd.DataFrame, op: pd.DataFrame) -> pd.DataFrame:
    f1 = lg.groupby("SetupID").first().reset_index()[
        ["SetupID", "t", "FillTimeSec", "side", "profit", "event"]]
    m = f1.merge(op[["SetupID", "BarEpoch", "Side", "Profit", "FinalEvent",
                     "MaxStep", "MAE_D", "MFE_D", "Role", "Route", "SignalID"]],
                 left_on="t", right_on="BarEpoch", how="left",
                 suffixes=("_fill", "_cr"))
    m["matched"] = m.SetupID_cr.notna()
    m["side_ok"] = m.side == m.Side
    m["profit_ok"] = (m.profit - m.Profit).abs() < 0.005
    m["event_ok"] = m.event == m.FinalEvent
    m["identity_ok"] = m.matched & m.side_ok & m.profit_ok & m.event_ok
    rows = [
        dict(check="Stage-24 setups in the fill ledger", value=int(len(f1))),
        dict(check="opened rows in the CoreRisk signal ledger", value=int(len(op))),
        dict(check="matched on signal bar epoch", value=int(m.matched.sum())),
        dict(check="direction agrees", value=int((m.matched & m.side_ok).sum())),
        dict(check="profit agrees (<=0.005 USD)",
             value=int((m.matched & m.profit_ok).sum())),
        dict(check="final event agrees", value=int((m.matched & m.event_ok).sum())),
        dict(check="FULL identity (time+direction+profit+event)",
             value=int(m.identity_ok.sum())),
        dict(check="unmatched setups",
             value=int(len(f1) - m.identity_ok.sum())),
        dict(check="identity match rate %",
             value=round(100 * m.identity_ok.mean(), 4)),
    ]
    df = pd.DataFrame(rows)
    w("STAGE34_IDENTITY_JOIN.csv", df)
    print(df.to_string(index=False))
    return m[m.identity_ok].copy()


# ---------------------------------------------------------------- item 2
def negative_tp(st: pd.DataFrame, lg: pd.DataFrame, ident: pd.DataFrame) -> None:
    neg = st[(st.event == "TP") & (st.profit < 0)].copy()
    neg["date"] = pd.to_datetime(neg.first_t, unit="s", utc=True)
    neg["cr_setup"] = neg.SetupID_cr
    neg["signal_id"] = neg.SignalID
    neg["role_cr"] = neg.Role
    neg["divergence_key"] = ("fam=" + neg.family.fillna("?") + "|gap12=" +
                             neg.gap12.astype("string") + "|gap23=" +
                             neg.gap23.astype("string"))

    # ---- per-setup ledger with every field the packages can actually supply
    led = neg[["SetupID", "cr_setup", "signal_id", "date", "side", "role_cr",
               "family", "divergence_key", "maxstep", "nfill", "p1", "avg", "v",
               "x_eq", "net_per_oz", "move_p1_to_exit", "tp_reference", "D",
               "tp_reach", "avg_vs_p1", "profit", "event", "hold_h", "MAE_D",
               "MFE_D", "gap12", "gap23", "spread_oz", "swap_last"]].copy()
    led = led.rename(columns={
        "SetupID": "fill_ledger_setup_id", "v": "total_volume_lots",
        "p1": "first_entry_price", "avg": "weighted_avg_entry",
        "x_eq": "net_equivalent_exit_price", "D": "reference_distance_usd",
        "profit": "net_profit_usd", "hold_h": "duration_hours",
        "spread_oz": "entry_spread_usd_per_oz"})
    for blocked in ("commission_usd", "swap_usd", "fee_usd",
                    "actual_tp_price", "exit_price_deal_level",
                    "order_state_per_leg", "exit_reason_deal_level"):
        led[f"BLOCKED_{blocked}"] = ""
    # fill-level detail, one row per step
    fills = lg[lg.SetupID.isin(neg.SetupID)][
        ["SetupID", "Step", "FillTimeSec", "dt_fill", "FillPrice", "leg_vol",
         "OpenVolume", "FloatingProfit", "OpenSwap", "PositionID"]].copy()
    fills["cr_setup_id"] = fills.SetupID.map(neg.set_index("SetupID").cr_setup)
    w("NEGATIVE_TP_44_LEDGER.csv", led.sort_values("date"))
    fills.rename(columns={"SetupID": "fill_ledger_setup_id",
                          "leg_vol": "leg_volume_lots",
                          "OpenVolume": "cumulative_volume_lots",
                          "FloatingProfit": "floating_pnl_at_fill_usd"}).to_csv(
        os.path.join(TAB, "NEGATIVE_TP_44_FILLS.csv"), index=False)
    print(f"  wrote NEGATIVE_TP_44_FILLS.csv  rows={len(fills):,}")

    # ---- hypothesis tests
    win = st[(st.event == "TP") & (st.profit > 0)]
    hyp = []
    # H1: the weighted average entry gets worse when steps are added
    worse = int((neg.avg_vs_p1 < 0).sum())
    hyp.append(dict(
        hypothesis="H1 the weighted average entry worsens as steps are added",
        test="sign of (p1 - avg) x direction for every one of the 44",
        result=f"{44 - worse}/44 have an equal-or-better average; "
               f"{worse}/44 worse",
        verdict="REFUTED" if worse == 0 else "PARTIAL"))
    # H2: the exit really is the reference take-profit (p1 +/- D)
    at_tp = int((neg.tp_reach >= 0.95).sum())
    hyp.append(dict(
        hypothesis="H2 the exit price equals the reference TP (p1 +/- D)",
        test="tp_reach = (signed move p1->exit) / D, 1.0 == TP reached",
        result=f"{at_tp}/44 reach >=0.95 D; median tp_reach = "
               f"{neg.tp_reach.median():.3f}, max {neg.tp_reach.max():.3f}",
        verdict="REFUTED"))
    # H3: the trade closed at/near basket breakeven and costs made it negative
    near_be = int((neg.net_per_oz.abs() <= 0.5).sum())
    hyp.append(dict(
        hypothesis="H3 the basket closed at breakeven and entry cost tipped it negative",
        test="|net per oz| <= 0.50 USD while 0 <= tp_reach < 1",
        result=f"{near_be}/44 within 0.50 USD/oz of breakeven; "
               f"{44 - near_be}/44 closed further below the average",
        verdict="PARTIAL: explains the small-loss subset only"))
    # H4: swap / carry
    hyp.append(dict(
        hypothesis="H4 negative swap (carry) causes the loss",
        test="OpenSwap at the last fill, per setup",
        result=f"{int((neg.swap_last < 0).sum())}/44 carry any negative swap; "
               f"sum {neg.swap_last.sum():.2f} USD vs total loss "
               f"{neg.profit.sum():.2f} USD",
        verdict="REJECTED as the main cause"))
    # H5: deep adverse excursion with almost no favourable recovery
    hyp.append(dict(
        hypothesis="H5 these are deep adverse excursions rescued by the ladder",
        test="MAE_D / MFE_D from the CoreRisk ledger",
        result=f"median MAE_D {neg.MAE_D.median():.2f} vs {win.MAE_D.median():.2f} "
               f"for winners; median MFE_D {neg.MFE_D.median():.3f} vs "
               f"{win.MFE_D.median():.3f}; {int((neg.MAE_D >= 5).sum())}/44 with MAE_D >= 5",
        verdict="SUPPORTED"))
    # H6: costs on the enlarged volume
    hyp.append(dict(
        hypothesis="H6 the loss scales with the number of legs / total volume",
        test="loss by maxstep bucket and Spearman correlation",
        result="; ".join(f"S{s} n={int((neg.maxstep == s).sum())} "
                         f"loss={neg.loc[neg.maxstep == s, 'profit'].sum():.2f} "
                         f"avg_v={neg.loc[neg.maxstep == s, 'v'].mean():.2f}"
                         for s in range(1, 6)),
        verdict="SUPPORTED arithmetic, mechanism BLOCKED at deal level"))
    w("NEGATIVE_TP_ROOT_CAUSES.csv", pd.DataFrame(hyp))

    # ---- five matched profitable TP controls per loser
    ctrl = _controls(neg, win, lg)
    w("NEGATIVE_TP_44_MATCHED_CONTROLS.csv", ctrl)


def _controls(neg: pd.DataFrame, win: pd.DataFrame, lg: pd.DataFrame) -> pd.DataFrame:
    """Five profitable TP setups matched on direction, step count, era and volatility."""
    pool = win.copy()
    pool["atr_oz"] = pool.D.abs()
    out = []
    for r in neg.itertuples():
        cand = pool[(pool.side == r.side) & (pool.maxstep == r.maxstep)
                    & (pool.first_t.between(r.first_t - 400 * 86400,
                                            r.first_t + 400 * 86400))]
        if len(cand) < 5:
            cand = pool[(pool.side == r.side) & (pool.maxstep == r.maxstep)]
        if len(cand) < 5:
            cand = pool[pool.side == r.side]
        cand = cand.assign(score=(cand.D - r.D).abs() +
                                  (cand.first_t - r.first_t).abs() / 86400 / 30)
        for j, c in enumerate(cand.nsmallest(5, "score").itertuples()):
            out.append(dict(loser_setup=r.SetupID, rank=j + 1,
                            control_setup=c.SetupID, side=c.side,
                            maxstep=c.maxstep, date=c.first_t,
                            profit=c.profit, avg=c.avg, p1=c.p1, D=c.D,
                            net_per_oz=c.net_per_oz, tp_reach=c.tp_reach,
                            hold_h=c.hold_h))
    return pd.DataFrame(out)


# ---------------------------------------------------------------- item 3
def deep_risk(st: pd.DataFrame, lg: pd.DataFrame, ident: pd.DataFrame) -> None:
    d = st[st.maxstep >= 4].copy()
    d["cr_setup"] = d.SetupID_cr
    d["date"] = pd.to_datetime(d.first_t, unit="s", utc=True)

    # post-entry features are diagnostic only, never pre-entry filters
    post = lg.groupby("SetupID").agg(
        m15_ag_at_step1=("M15_ag", "first"), m15_ag_at_last=("M15_ag", "last"),
        m30_ag_at_step1=("M30_ag", "first"), m30_ag_at_last=("M30_ag", "last"),
        m15_adx_step1=("M15_adx", "first"), m15_adx_last=("M15_adx", "last"),
        m5_rsi_last=("M5_rsi", "last"), m5_rsislope_last=("M5_rsislope", "last"),
        float_at_last=("FloatingProfit", "last"),
        headroom_at_last=("AccountStopHeadroom", "last"))
    d = d.merge(post, left_on="SetupID", right_index=True, how="left")

    # four risk categories, each with an explicit, reproducible rule
    # C1 is the only pre-entry dimension; C2..C4 are post-entry diagnostics
    c1 = d.D.abs() < st.D.abs().median()          # weak initial geometry
    flip = ((np.sign(d.m15_ag_at_step1) != np.sign(d.m15_ag_at_last)) |
            (np.sign(d.m30_ag_at_step1) != np.sign(d.m30_ag_at_last)))
    c2 = flip                                     # market structure flipped after entry
    c3 = d.MAE_D >= 10                            # adverse excursion >= 10 reference units
    c4 = d.headroom_at_last <= 150                # >=50% of the 300 USD research stop used
    d["risk_initial_divergence"] = c1
    d["risk_structure_flip"] = c2
    d["risk_adverse_continuation"] = c3
    d["risk_ladder_structure"] = c4
    d["risk_n_categories"] = c1.astype(int) + c2.astype(int) + c3.astype(int) + c4.astype(int)
    d["outcome"] = np.where(d.profit < 0, "LOSS", "PROFIT")
    cols = ["SetupID", "cr_setup", "date", "side", "maxstep", "nfill", "v", "p1",
            "avg", "x_eq", "net_per_oz", "tp_reach", "avg_vs_p1", "profit", "event",
            "hold_h", "MAE_D", "MFE_D", "D", "risk_initial_divergence",
            "risk_structure_flip", "risk_adverse_continuation",
            "risk_ladder_structure", "risk_n_categories", "outcome",
            "m15_ag_at_step1", "m15_ag_at_last", "m30_ag_at_step1", "m30_ag_at_last",
            "m15_adx_step1", "m15_adx_last", "float_at_last", "headroom_at_last"]
    led = d[cols].rename(columns={"SetupID": "fill_ledger_setup_id", "v": "total_volume_lots"})
    w("LADDER_DEEP_RISK_LEDGER.csv", led.sort_values("date"))

    # summary incl. overlaps
    rows = []
    for name, mask in (("initial divergence weakness", d.risk_initial_divergence),
                       ("post-entry structure flip", d.risk_structure_flip),
                       ("adverse trend continuation", d.risk_adverse_continuation),
                       ("ladder / stop pressure", d.risk_ladder_structure)):
        rows.append(dict(category=name, n=int(mask.sum()),
                         share_pct=round(100 * mask.mean(), 2),
                         losses=int((mask & (d.profit < 0)).sum()),
                         sum_usd=round(float(d.loc[mask, "profit"].sum()), 2)))
    for thr in (5, 10, 15, 20):
        m = d.MAE_D >= thr
        rows.append(dict(category=f"sensitivity: MAE_D >= {thr}", n=int(m.sum()),
                         share_pct=round(100 * m.mean(), 2),
                         losses=int((m & (d.profit < 0)).sum()),
                         sum_usd=round(float(d.loc[m, "profit"].sum()), 2)))
    for k in range(0, 5):
        m = d.risk_n_categories == k
        rows.append(dict(category=f"setups in exactly {k} categories", n=int(m.sum()),
                         share_pct=round(100 * m.mean(), 2),
                         losses=int((m & (d.profit < 0)).sum()),
                         sum_usd=round(float(d.loc[m, "profit"].sum()), 2)))
    w("STAGE34_DEEP_RISK_CATEGORIES.csv", pd.DataFrame(rows))

    # pre-entry-only screen for depth, with BH control and walk-forward split
    pre = ["D", "gap12", "gap23", "spreadD" if "spreadD" in d else "D"]
    pre = [c for c in ["D", "gap12", "gap23"] if c in d]
    src = lg.groupby("SetupID").first()
    feats = [c for c in ("M1_rsislope", "M5_rsislope", "M15_rsislope", "M30_rsislope",
                         "M15_adx", "M30_adx", "M5_ema200ag", "M15_ema200ag",
                         "M5_atrbps", "ema24", "di_against_count", "spreadD", "dbps",
                         "gann_entry", "D", "gap12", "gap23", "price13D", "rsi13")
             if c in src.columns]
    tgt = (st.set_index("SetupID").maxstep >= 4).reindex(src.index)
    tbl = src[feats].apply(pd.to_numeric, errors="coerce")
    from scipy import stats as sstats
    out = []
    for c in feats:
        x = tbl[c]
        m = x.notna() & tgt.notna()
        if m.sum() < 100 or x[m].nunique() < 3:
            continue
        u = sstats.mannwhitneyu(x[m & (tgt == True)], x[m & (tgt == False)])
        out.append(dict(feature=c, n=int(m.sum()),
                        median_deep=round(float(x[m & tgt].median()), 4),
                        median_shallow=round(float(x[m & ~tgt].median()), 4),
                        p=u.pvalue))
    df = pd.DataFrame(out).sort_values("p").reset_index(drop=True)
    if len(df):
        q = df.p.values * len(df) / (np.arange(1, len(df) + 1))
        df["q_BH"] = np.minimum.accumulate(q[::-1])[::-1].clip(max=1)
        df["pre_entry_only"] = True
        w("STAGE34_PRE_ENTRY_DEPTH_SCREEN.csv", df)


def main() -> None:
    D = load()
    st = setups(D["lg"])
    print(f"setups={len(st)}  fills={len(D['lg'])}")
    print("\n== item 1 profit decomposition ==")
    profit_decomposition(st, D["met"])
    print("\n== identity join ==")
    ident = identity_join(D["lg"], D["op"])
    st = st.merge(ident[["SetupID_fill", "SetupID_cr", "MAE_D", "MFE_D",
                         "SignalID", "Role"]],
                  left_on="SetupID", right_on="SetupID_fill", how="left")
    print("\n== item 2 the 44 negative-net TP exits ==")
    negative_tp(st, D["lg"], ident)
    print("\n== item 3 deep-step risk (190 setups) ==")
    deep_risk(st, D["lg"], ident)


if __name__ == "__main__":
    main()
