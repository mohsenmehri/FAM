#!/usr/bin/env python3
"""
Phase 3 — Part 2: Divergence Research (All 1,091,196 Research Candidates + 7,053 Trading Signals
+ 1,094,250 MarketEdge Records across ALL 8 Horizons: 5m, 10m, 15m, 30m, 60m, 120m, 180m, 240m)

Controls explicitly for:
  1. Censoring (Complete_H = 1)
  2. Market gaps (GapContaminated_H = 0)
  3. Pivot-level overlapping combinations (CandidateRankOnPivot = 1)
  4. Horizon-level overlapping time windows (strictly non-overlapping thinned series spaced >= H minutes)

Reports exact sample sizes, 95% confidence intervals, and 12-year annual stability (2014–2025).
"""
from __future__ import annotations

import argparse
import json
import math
import sys
from pathlib import Path
from typing import Dict, List

import duckdb
import numpy as np

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts.phase3_quant_research.common import (
    FILE2_ROOT_DEFAULT,
    HORIZON_MINUTES,
    HORIZONS_8,
    OUT_DIR_DEFAULT,
    get_run_dir,
    verify_mq5_untouched,
    wilson_ci,
    write_csv,
)


def _fmt(v, nd=4):
    if v is None or (isinstance(v, float) and (math.isnan(v) or math.isinf(v))):
        return ""
    return f"{float(v):.{nd}f}"


def run_part2(file2_root: Path = FILE2_ROOT_DEFAULT, out_dir: Path = OUT_DIR_DEFAULT) -> Dict:
    out_dir.mkdir(parents=True, exist_ok=True)
    run_dir = get_run_dir(file2_root)
    dc_path = str(
        run_dir
        / "FAM_MT5Research_TESTER_123456_XAUUSD_20140103_000000_T421755000_U889_A42298BB9_XAUUSD_PERIOD_M1_DivergenceCandidates.csv"
    )
    me_path = str(run_dir / "MarketEdge_MARKET_EDGE_MFE_ATR_12_V1_XAUUSD.csv")

    con = duckdb.connect()
    con.execute("PRAGMA threads=4")

    # 1. Materialize a compact DuckDB table joining MarketEdge (all 1,094,250 rows) with DivergenceCandidates
    #    (to bring MinPromATR14, GapSymmetry, PriceSpreadATR14, RSISpread, ProminenceScore, RSIScore, PriceScore)
    h_cols = []
    for h in HORIZONS_8:
        h_cols.extend([
            f"CAST(m.MFE_{h} AS DOUBLE) AS MFE_{h}",
            f"CAST(m.MAE_{h} AS DOUBLE) AS MAE_{h}",
            f"CAST(m.MFE_ATR_{h} AS DOUBLE) AS MFE_ATR_{h}",
            f"CAST(m.MAE_ATR_{h} AS DOUBLE) AS MAE_ATR_{h}",
            f"CAST(m.Return_{h} AS DOUBLE) AS Return_{h}",
            f"m.TouchOrder_1ATR_{h} AS TouchOrder_1ATR_{h}",
            f"CAST(m.Complete_{h} AS INTEGER) AS Complete_{h}",
            f"CAST(m.GapContaminated_{h} AS INTEGER) AS GapContaminated_{h}",
        ])
    h_sql = ",\n        ".join(h_cols)

    print("[Part 2] Loading 1,091,196 DivergenceCandidates + 1,094,250 MarketEdge rows into DuckDB...")
    con.execute(f"""
        CREATE TEMP TABLE dc AS
        SELECT
            CandidateID,
            Side AS DC_Side,
            PatternType AS DC_PatternType,
            PivotScale AS DC_PivotScale,
            CAST(Gap12 AS DOUBLE) AS DC_Gap12,
            CAST(Gap23 AS DOUBLE) AS DC_Gap23,
            CAST(Span AS DOUBLE) AS DC_Span,
            CAST(PriceSpreadATR14 AS DOUBLE) AS PriceSpreadATR14,
            CAST(RSISpread AS DOUBLE) AS RSISpread,
            CAST(MinPromATR14 AS DOUBLE) AS MinPromATR14,
            CAST(GapSymmetry AS DOUBLE) AS GapSymmetry,
            CAST(QualityScore AS DOUBLE) AS DC_QualityScore,
            CAST(PriceScore AS DOUBLE) AS PriceScore,
            CAST(RSIScore AS DOUBLE) AS RSIScore,
            CAST(ProminenceScore AS DOUBLE) AS ProminenceScore,
            CAST(SymmetryScore AS DOUBLE) AS SymmetryScore,
            CAST(ZoneScore AS DOUBLE) AS ZoneScore,
            CAST(ValidComboCountOnPivot AS INTEGER) AS DC_ValidComboCount,
            CAST(CandidateRankOnPivot AS INTEGER) AS DC_RankOnPivot
        FROM read_csv('{dc_path}', delim=';', header=true)
    """)
    dc_total = con.execute("SELECT COUNT(*) FROM dc").fetchone()[0]
    assert dc_total == 1091196, f"Expected 1,091,196 candidates, got {dc_total}"

    con.execute(f"""
        CREATE TEMP TABLE me AS
        SELECT
            m.MarketSignalID,
            m.CandidateID,
            m.RecordSource,
            COALESCE(m.MatchType, 'RESEARCH_ONLY') AS MatchType,
            m.Direction,
            m.PatternType,
            m.PivotScale,
            CAST(m.T0Year AS INTEGER) AS T0Year,
            m.T0BarTime,
            EPOCH(CAST(m.T0BarTime AS TIMESTAMP)) AS T0EpochSec,
            CAST(m.T0Close AS DOUBLE) AS T0Close,
            CAST(m.T0ATR AS DOUBLE) AS T0ATR,
            CAST(m.T0SpreadPrice AS DOUBLE) AS T0SpreadPrice,
            CAST(m.T0SpreadToATR AS DOUBLE) AS T0SpreadToATR,
            CAST(m.Gap12Bars AS DOUBLE) AS Gap12Bars,
            CAST(m.Gap23Bars AS DOUBLE) AS Gap23Bars,
            CAST(m.PivotSpanBars AS DOUBLE) AS PivotSpanBars,
            CAST(m.PriceSpanATR AS DOUBLE) AS PriceSpanATR,
            CAST(m.RSISpan AS DOUBLE) AS RSISpan,
            CAST(m.QualityScore AS DOUBLE) AS QualityScore,
            CAST(m.ValidComboCountOnPivot AS INTEGER) AS ValidComboCountOnPivot,
            CAST(m.CandidateRankOnPivot AS INTEGER) AS CandidateRankOnPivot,
            CAST(m.WasExecuted AS INTEGER) AS WasExecuted,
            CAST(m.IsCensored AS INTEGER) AS IsCensored,
            CAST(m.DataGapDetected AS INTEGER) AS DataGapDetected,
            m.TrendRegime_H1,
            m.TrendRegime_H4,
            CAST(m.MTFEMA200Align AS DOUBLE) AS MTFEMA200Align,
            CAST(m.MTFDIAlign AS DOUBLE) AS MTFDIAlign,
            d.PriceSpreadATR14,
            d.RSISpread,
            d.MinPromATR14,
            d.GapSymmetry,
            d.PriceScore,
            d.RSIScore,
            d.ProminenceScore,
            d.SymmetryScore,
            d.ZoneScore,
            {h_sql}
        FROM read_csv('{me_path}', delim=',', header=true) m
        LEFT JOIN dc d ON m.CandidateID = d.CandidateID
    """)
    me_total = con.execute("SELECT COUNT(*) FROM me").fetchone()[0]
    print(f"[Part 2] Loaded dc={dc_total:,}, me={me_total:,}")

    # 2. Verify directional sign of Return_60m on SELL & compute Spread vs T0ATR diagnostic
    sign_diag = con.execute("""
        SELECT Direction,
               COUNT(*) AS n,
               AVG(T0SpreadPrice) AS avg_spread_usd,
               AVG(T0ATR) AS avg_t0atr_usd,
               MEDIAN(T0SpreadToATR) AS med_spread_to_atr,
               AVG(CASE WHEN Return_60m > 0 THEN 1.0 ELSE 0.0 END) AS pos_ret_rate_60m,
               AVG(CASE WHEN TouchOrder_1ATR_60m = 'FAV_FIRST' THEN 1.0 ELSE 0.0 END) AS fav_first_rate_60m,
               AVG(CASE WHEN TouchOrder_1ATR_60m = 'ADV_FIRST' THEN 1.0 ELSE 0.0 END) AS adv_first_rate_60m
        FROM me
        WHERE Complete_60m = 1 AND GapContaminated_60m = 0
        GROUP BY Direction
    """).fetchall()
    spread_atr_diag = {
        r[0]: {
            "n_clean_60m": int(r[1]),
            "avg_spread_usd": round(float(r[2]), 4),
            "avg_t0atr4_m1_usd": round(float(r[3]), 4),
            "median_spread_to_atr4": round(float(r[4]), 3),
            "pos_return_60m_rate": round(float(r[5]), 4),
            "fav_first_1atr_60m_rate": round(float(r[6]), 4),
            "adv_first_1atr_60m_rate": round(float(r[7]), 4),
        }
        for r in sign_diag
    }

    # 3. Censoring, Gap & Overlap Control Census across ALL 8 Horizons
    horizon_control_rows = []
    for h in HORIZONS_8:
        r = con.execute(f"""
            SELECT
                COUNT(*) AS total_rows,
                SUM(CASE WHEN Complete_{h} = 1 THEN 1 ELSE 0 END) AS complete_n,
                SUM(CASE WHEN Complete_{h} = 1 AND GapContaminated_{h} = 0 THEN 1 ELSE 0 END) AS clean_nogap_n,
                SUM(CASE WHEN Complete_{h} = 1 AND GapContaminated_{h} = 0
                         AND (CandidateRankOnPivot = 1 OR RecordSource = 'TRADING_PATTERN_INDEPENDENT')
                    THEN 1 ELSE 0 END) AS dedup_pivot_clean_n,
                AVG(CASE WHEN Complete_{h} = 1 AND GapContaminated_{h} = 0
                         AND (CandidateRankOnPivot = 1 OR RecordSource = 'TRADING_PATTERN_INDEPENDENT')
                    THEN 10000.0 * Return_{h} / NULLIF(T0Close, 0) END) AS mean_ret_bps,
                AVG(CASE WHEN Complete_{h} = 1 AND GapContaminated_{h} = 0
                         AND (CandidateRankOnPivot = 1 OR RecordSource = 'TRADING_PATTERN_INDEPENDENT')
                    THEN CASE WHEN Return_{h} > 0 THEN 1.0 ELSE 0.0 END END) AS win_rate,
                AVG(CASE WHEN Complete_{h} = 1 AND GapContaminated_{h} = 0
                         AND (CandidateRankOnPivot = 1 OR RecordSource = 'TRADING_PATTERN_INDEPENDENT')
                    THEN MFE_{h} END) AS mean_mfe_usd,
                AVG(CASE WHEN Complete_{h} = 1 AND GapContaminated_{h} = 0
                         AND (CandidateRankOnPivot = 1 OR RecordSource = 'TRADING_PATTERN_INDEPENDENT')
                    THEN MAE_{h} END) AS mean_mae_usd,
                AVG(CASE WHEN Complete_{h} = 1 AND GapContaminated_{h} = 0
                         AND (CandidateRankOnPivot = 1 OR RecordSource = 'TRADING_PATTERN_INDEPENDENT')
                    THEN MFE_ATR_{h} END) AS mean_mfe_atr,
                AVG(CASE WHEN Complete_{h} = 1 AND GapContaminated_{h} = 0
                         AND (CandidateRankOnPivot = 1 OR RecordSource = 'TRADING_PATTERN_INDEPENDENT')
                    THEN MAE_ATR_{h} END) AS mean_mae_atr,
                AVG(CASE WHEN Complete_{h} = 1 AND GapContaminated_{h} = 0
                         AND (CandidateRankOnPivot = 1 OR RecordSource = 'TRADING_PATTERN_INDEPENDENT')
                    THEN CASE WHEN TouchOrder_1ATR_{h} = 'FAV_FIRST' THEN 1.0 ELSE 0.0 END END) AS fav_first_rate
            FROM me
        """).fetchone()
        horizon_control_rows.append({
            "Horizon": h,
            "HorizonMin": HORIZON_MINUTES[h],
            "TotalRows": int(r[0]),
            "CompleteN": int(r[1]),
            "CensoredPct": _fmt(100.0 * (1.0 - r[1] / r[0]), 2),
            "CleanNoGapN": int(r[2]),
            "GapContamPctOfComplete": _fmt(100.0 * (1.0 - r[2] / r[1]), 2),
            "DedupPivotCleanN": int(r[3]),
            "MeanReturn_Bps": _fmt(r[4], 3),
            "WinRate_RetGt0_Pct": _fmt(100.0 * r[5], 2),
            "MeanMFE_USD": _fmt(r[6], 3),
            "MeanMAE_USD": _fmt(r[7], 3),
            "MFE_to_MAE_Ratio": _fmt(r[6] / r[7] if r[7] else np.nan, 4),
            "MeanMFE_ATR4": _fmt(r[8], 3),
            "MeanMAE_ATR4": _fmt(r[9], 3),
            "FirstTouch_Fav1ATR_Pct": _fmt(100.0 * r[10], 2),
        })
    write_csv(out_dir / "divergence_8horizons_controls_summary.csv", horizon_control_rows)

    # 4. ALL 16 Core Cells (PatternType x Direction x PivotScale) across ALL 8 Horizons
    #    using BOTH DedupPivotClean AND Strictly Non-Overlapping Time-Thinned series (>= H min spacing)!
    print("[Part 2] Computing 16 cells x 8 horizons with strict non-overlapping thinning & annual stability...")
    cells_16_rows: List[Dict] = []

    for h in HORIZONS_8:
        h_sec = HORIZON_MINUTES[h] * 60
        # Pull clean pivot-deduped rows sorted by (PatternType, Direction, PivotScale, T0EpochSec) for exact thinning
        raw_h = con.execute(f"""
            SELECT PatternType, Direction, PivotScale, T0Year, T0EpochSec,
                   10000.0 * Return_{h} / NULLIF(T0Close, 0) AS net_ret_bps,
                   10000.0 * (Return_{h} + T0SpreadPrice) / NULLIF(T0Close, 0) AS gross_ret_bps,
                   MFE_{h}, MAE_{h}, MFE_ATR_{h}, MAE_ATR_{h},
                   CASE WHEN TouchOrder_1ATR_{h} = 'FAV_FIRST' THEN 1 ELSE 0 END AS fav_first
            FROM me
            WHERE RecordSource IN ('RESEARCH_CANDIDATE', 'RESEARCH_AND_TRADING_EXACT')
              AND Complete_{h} = 1 AND GapContaminated_{h} = 0
              AND CandidateRankOnPivot = 1
              AND PatternType IS NOT NULL AND Direction IS NOT NULL AND PivotScale IS NOT NULL
            ORDER BY PatternType, Direction, PivotScale, T0EpochSec
        """).fetchall()

        # Group and apply exact >= h_sec non-overlapping thinning
        groups_all: Dict[tuple, list] = {}
        groups_no: Dict[tuple, list] = {}
        last_t: Dict[tuple, float] = {}
        for row in raw_h:
            key = (row[0], row[1], row[2])
            groups_all.setdefault(key, []).append(row)
            t_sec = row[4]
            if key not in last_t or (t_sec - last_t[key]) >= h_sec:
                groups_no.setdefault(key, []).append(row)
                last_t[key] = t_sec

        for key in sorted(groups_all.keys()):
            pt, side, scale = key
            arr_all = groups_all[key]
            arr_no = groups_no.get(key, [])
            n_dedup = len(arr_all)
            n_no = len(arr_no)
            ret_bps = np.array([x[5] for x in arr_no if x[5] is not None], dtype=np.float64)
            gret_bps = np.array([x[6] for x in arr_no if x[6] is not None], dtype=np.float64)
            mfe_u = np.array([x[7] for x in arr_no if x[7] is not None], dtype=np.float64)
            mae_u = np.array([x[8] for x in arr_no if x[8] is not None], dtype=np.float64)
            mfe_a = np.array([x[9] for x in arr_no if x[9] is not None], dtype=np.float64)
            mae_a = np.array([x[10] for x in arr_no if x[10] is not None], dtype=np.float64)
            wins = int(np.sum(ret_bps > 0))
            gwins = int(np.sum(gret_bps > 0))
            favs = int(sum(x[11] for x in arr_no))

            mean_bps = float(np.mean(ret_bps)) if len(ret_bps) else np.nan
            se_bps = (float(np.std(ret_bps, ddof=1)) / math.sqrt(len(ret_bps))) if len(ret_bps) > 1 else np.nan
            ci_lo_bps = mean_bps - 1.959964 * se_bps if not math.isnan(se_bps) else np.nan
            ci_hi_bps = mean_bps + 1.959964 * se_bps if not math.isnan(se_bps) else np.nan
            gmean_bps = float(np.mean(gret_bps)) if len(gret_bps) else np.nan
            gse_bps = (float(np.std(gret_bps, ddof=1)) / math.sqrt(len(gret_bps))) if len(gret_bps) > 1 else np.nan
            wr, wr_lo, wr_hi = wilson_ci(wins, len(ret_bps))
            gwr, _, _ = wilson_ci(gwins, len(gret_bps))
            ff, ff_lo, ff_hi = wilson_ci(favs, n_no)

            # Annual stability across 2014..2025 on strictly non-overlapping observations (gross & net)
            by_yr_net: Dict[int, list] = {}
            by_yr_gross: Dict[int, list] = {}
            for x in arr_no:
                if x[5] is not None:
                    by_yr_net.setdefault(x[3], []).append(x[5])
                if x[6] is not None:
                    by_yr_gross.setdefault(x[3], []).append(x[6])
            yr_means_net = [float(np.mean(v)) for y, v in sorted(by_yr_net.items()) if len(v) >= 5]
            yr_means_gross = [float(np.mean(v)) for y, v in sorted(by_yr_gross.items()) if len(v) >= 5]
            yrs_pos_net = sum(1 for m in yr_means_net if m > 0)
            yrs_pos_gross = sum(1 for m in yr_means_gross if m > 0)
            yrs_tot = len(yr_means_net)

            cells_16_rows.append({
                "Horizon": h,
                "PatternType": pt,
                "Direction": side,
                "PivotScale": scale,
                "N_DedupPivotClean": n_dedup,
                "N_NonOverlapClean": n_no,
                "NetMeanReturn_Bps_NO": _fmt(mean_bps, 3),
                "NetCI95_Low_Bps_NO": _fmt(ci_lo_bps, 3),
                "NetCI95_High_Bps_NO": _fmt(ci_hi_bps, 3),
                "GrossMeanReturn_Bps_NO": _fmt(gmean_bps, 3),
                "GrossCI95_Low_Bps_NO": _fmt(gmean_bps - 1.959964 * gse_bps if not math.isnan(gse_bps) else np.nan, 3),
                "GrossCI95_High_Bps_NO": _fmt(gmean_bps + 1.959964 * gse_bps if not math.isnan(gse_bps) else np.nan, 3),
                "NetWinRate_Pct_NO": _fmt(100.0 * wr, 2),
                "GrossWinRate_Pct_NO": _fmt(100.0 * gwr, 2),
                "MeanMFE_USD_NO": _fmt(float(np.mean(mfe_u)), 3),
                "MeanMAE_USD_NO": _fmt(float(np.mean(mae_u)), 3),
                "MFE_MAE_Ratio_NO": _fmt(float(np.mean(mfe_u)) / float(np.mean(mae_u)) if np.mean(mae_u) else np.nan, 4),
                "MeanMFE_ATR4_NO": _fmt(float(np.mean(mfe_a)), 3),
                "MeanMAE_ATR4_NO": _fmt(float(np.mean(mae_a)), 3),
                "FirstTouch_Fav1ATR_Pct_NO": _fmt(100.0 * ff, 2),
                "NetYearsPositive": yrs_pos_net,
                "GrossYearsPositive": yrs_pos_gross,
                "YearsEvaluated": yrs_tot,
                "GrossAnnualStabilityPct": _fmt(100.0 * yrs_pos_gross / yrs_tot if yrs_tot else np.nan, 1),
                "WorstYear_GrossBps": _fmt(min(yr_means_gross) if yr_means_gross else np.nan, 2),
                "BestYear_GrossBps": _fmt(max(yr_means_gross) if yr_means_gross else np.nan, 2),
            })

    write_csv(out_dir / "divergence_16cells_8horizons.csv", cells_16_rows)

    # 5. Trading Pattern vs Research Candidate + Geometry/Quality Bins + Pre-Divergence Trend (60m primary + 15m/240m)
    print("[Part 2] Computing Trading vs Research Candidate, Geometry/Quality bins, and Pre-Divergence Trend...")
    geom_rows: List[Dict] = []

    def add_binned_analysis(group_name: str, bin_expr: str, where_extra: str = "1=1"):
        for h in ("15m", "60m", "240m"):
            q = con.execute(f"""
                WITH base AS (
                    SELECT {bin_expr} AS bin_val, T0Year,
                           10000.0 * Return_{h} / NULLIF(T0Close, 0) AS net_bps,
                           10000.0 * (Return_{h} + T0SpreadPrice) / NULLIF(T0Close, 0) AS gross_bps,
                           MFE_{h} AS mfe_u, MAE_{h} AS mae_u,
                           CASE WHEN Return_{h} > 0 THEN 1 ELSE 0 END AS is_win,
                           CASE WHEN (Return_{h} + T0SpreadPrice) > 0 THEN 1 ELSE 0 END AS is_gwin,
                           CASE WHEN TouchOrder_1ATR_{h} = 'FAV_FIRST' THEN 1 ELSE 0 END AS is_fav
                    FROM me
                    WHERE Complete_{h} = 1 AND GapContaminated_{h} = 0
                      AND (CandidateRankOnPivot = 1 OR RecordSource = 'TRADING_PATTERN_INDEPENDENT')
                      AND {where_extra}
                ),
                yr_agg AS (
                    SELECT bin_val, T0Year, AVG(gross_bps) AS yr_gmean, COUNT(*) AS yr_n
                    FROM base WHERE bin_val IS NOT NULL
                    GROUP BY bin_val, T0Year
                ),
                stab AS (
                    SELECT bin_val,
                           SUM(CASE WHEN yr_n >= 10 AND yr_gmean > 0 THEN 1 ELSE 0 END) AS yrs_pos,
                           SUM(CASE WHEN yr_n >= 10 THEN 1 ELSE 0 END) AS yrs_tot
                    FROM yr_agg GROUP BY bin_val
                )
                SELECT b.bin_val,
                       COUNT(*) AS n,
                       AVG(b.net_bps) AS mean_net_bps,
                       STDDEV_SAMP(b.net_bps) AS sd_net_bps,
                       AVG(b.gross_bps) AS mean_gross_bps,
                       STDDEV_SAMP(b.gross_bps) AS sd_gross_bps,
                       SUM(b.is_win) AS wins,
                       SUM(b.is_gwin) AS gwins,
                       AVG(b.mfe_u) AS mean_mfe,
                       AVG(b.mae_u) AS mean_mae,
                       SUM(b.is_fav) AS favs,
                       s.yrs_pos, s.yrs_tot
                FROM base b
                LEFT JOIN stab s ON b.bin_val = s.bin_val
                WHERE b.bin_val IS NOT NULL
                GROUP BY b.bin_val, s.yrs_pos, s.yrs_tot
                ORDER BY b.bin_val
            """).fetchall()
            for r in q:
                n = int(r[1])
                m_net = float(r[2]) if r[2] is not None else np.nan
                se_net = (float(r[3]) / math.sqrt(n)) if (r[3] is not None and n > 1) else np.nan
                m_gr = float(r[4]) if r[4] is not None else np.nan
                se_gr = (float(r[5]) / math.sqrt(n)) if (r[5] is not None and n > 1) else np.nan
                wr, _, _ = wilson_ci(int(r[6]), n)
                gwr, _, _ = wilson_ci(int(r[7]), n)
                ff, _, _ = wilson_ci(int(r[10]), n)
                geom_rows.append({
                    "Dimension": group_name,
                    "Horizon": h,
                    "Bin": str(r[0]),
                    "N_DedupClean": n,
                    "NetMeanReturn_Bps": _fmt(m_net, 3),
                    "NetCI95_Low_Bps": _fmt(m_net - 1.959964 * se_net if not math.isnan(se_net) else np.nan, 3),
                    "NetCI95_High_Bps": _fmt(m_net + 1.959964 * se_net if not math.isnan(se_net) else np.nan, 3),
                    "GrossMeanReturn_Bps": _fmt(m_gr, 3),
                    "GrossCI95_Low_Bps": _fmt(m_gr - 1.959964 * se_gr if not math.isnan(se_gr) else np.nan, 3),
                    "GrossCI95_High_Bps": _fmt(m_gr + 1.959964 * se_gr if not math.isnan(se_gr) else np.nan, 3),
                    "NetWinRate_Pct": _fmt(100.0 * wr, 2),
                    "GrossWinRate_Pct": _fmt(100.0 * gwr, 2),
                    "MFE_MAE_Ratio": _fmt(float(r[8]) / float(r[9]) if r[9] else np.nan, 4),
                    "FirstTouch_Fav1ATR_Pct": _fmt(100.0 * ff, 2),
                    "GrossYearsPositive": int(r[11]) if r[11] is not None else 0,
                    "YearsEvaluated": int(r[12]) if r[12] is not None else 0,
                })

    # Trading Pattern vs Research Candidate
    add_binned_analysis("RecordSource_x_MatchType", "RecordSource || '|' || MatchType")
    # Pre-divergence trend alignment (H1 & H4) split by PatternType
    add_binned_analysis(
        "PreDivTrend_H1_x_PatternType",
        "PatternType || '|' || CASE WHEN (Direction='BUY' AND TrendRegime_H1='UP') OR (Direction='SELL' AND TrendRegime_H1='DOWN') THEN 'WITH_H1_TREND' WHEN (Direction='BUY' AND TrendRegime_H1='DOWN') OR (Direction='SELL' AND TrendRegime_H1='UP') THEN 'COUNTER_H1_TREND' ELSE 'H1_RANGE' END",
        "TrendRegime_H1 IS NOT NULL AND PatternType IS NOT NULL",
    )
    add_binned_analysis(
        "PreDivTrend_H4_x_PatternType",
        "PatternType || '|' || CASE WHEN (Direction='BUY' AND TrendRegime_H4='UP') OR (Direction='SELL' AND TrendRegime_H4='DOWN') THEN 'WITH_H4_TREND' WHEN (Direction='BUY' AND TrendRegime_H4='DOWN') OR (Direction='SELL' AND TrendRegime_H4='UP') THEN 'COUNTER_H4_TREND' ELSE 'H4_RANGE' END",
        "TrendRegime_H4 IS NOT NULL AND PatternType IS NOT NULL",
    )
    # QualityScore quartiles
    add_binned_analysis(
        "QualityScore_Bin",
        "CASE WHEN QualityScore < 40 THEN 'Q1_LT40' WHEN QualityScore < 55 THEN 'Q2_40_55' WHEN QualityScore < 70 THEN 'Q3_55_70' ELSE 'Q4_GE70' END",
        "QualityScore IS NOT NULL AND QualityScore > 0",
    )
    # RSISpread bins
    add_binned_analysis(
        "RSISpread_Bin",
        "CASE WHEN RSISpread < 5 THEN 'B1_LT5' WHEN RSISpread < 10 THEN 'B2_5_10' WHEN RSISpread < 18 THEN 'B3_10_18' ELSE 'B4_GE18' END",
        "RSISpread IS NOT NULL",
    )
    # PriceSpreadATR14 bins
    add_binned_analysis(
        "PriceSpreadATR14_Bin",
        "CASE WHEN PriceSpreadATR14 < 1.5 THEN 'B1_LT1.5' WHEN PriceSpreadATR14 < 3.0 THEN 'B2_1.5_3.0' WHEN PriceSpreadATR14 < 5.0 THEN 'B3_3.0_5.0' ELSE 'B4_GE5.0' END",
        "PriceSpreadATR14 IS NOT NULL",
    )
    # MinPromATR14 bins
    add_binned_analysis(
        "MinPromATR14_Bin",
        "CASE WHEN MinPromATR14 < 0.8 THEN 'B1_LT0.8' WHEN MinPromATR14 < 1.5 THEN 'B2_0.8_1.5' WHEN MinPromATR14 < 2.5 THEN 'B3_1.5_2.5' ELSE 'B4_GE2.5' END",
        "MinPromATR14 IS NOT NULL",
    )
    # GapSymmetry bins
    add_binned_analysis(
        "GapSymmetry_Bin",
        "CASE WHEN GapSymmetry < 0.35 THEN 'B1_ASYM_LT0.35' WHEN GapSymmetry < 0.60 THEN 'B2_MOD_0.35_0.60' WHEN GapSymmetry < 0.80 THEN 'B3_BAL_0.60_0.80' ELSE 'B4_SYM_GE0.80' END",
        "GapSymmetry IS NOT NULL",
    )
    # PivotSpanBars bins
    add_binned_analysis(
        "PivotSpanBars_Bin",
        "CASE WHEN PivotSpanBars < 30 THEN 'B1_SHORT_LT30' WHEN PivotSpanBars < 60 THEN 'B2_MED_30_60' WHEN PivotSpanBars < 120 THEN 'B3_LONG_60_120' ELSE 'B4_XLONG_GE120' END",
        "PivotSpanBars IS NOT NULL",
    )

    write_csv(out_dir / "divergence_geometry_and_trend_bins.csv", geom_rows)

    # 6. Rank Best & Worst Combinations at 60m & 240m (strictly non-overlapping, PatternType x Direction x PivotScale x H4Trend)
    combo_rows = []
    for h in ("60m", "240m"):
        h_sec = HORIZON_MINUTES[h] * 60
        raw_c = con.execute(f"""
            SELECT PatternType, Direction, PivotScale,
                   CASE WHEN (Direction='BUY' AND TrendRegime_H4='UP') OR (Direction='SELL' AND TrendRegime_H4='DOWN') THEN 'WITH_H4'
                        WHEN (Direction='BUY' AND TrendRegime_H4='DOWN') OR (Direction='SELL' AND TrendRegime_H4='UP') THEN 'COUNTER_H4'
                        ELSE 'RANGE_H4' END AS h4_align,
                   T0Year, T0EpochSec,
                   10000.0 * Return_{h} / NULLIF(T0Close, 0) AS net_bps,
                   10000.0 * (Return_{h} + T0SpreadPrice) / NULLIF(T0Close, 0) AS gross_bps,
                   MFE_{h}, MAE_{h}
            FROM me
            WHERE RecordSource IN ('RESEARCH_CANDIDATE', 'RESEARCH_AND_TRADING_EXACT')
              AND Complete_{h} = 1 AND GapContaminated_{h} = 0
              AND CandidateRankOnPivot = 1
              AND TrendRegime_H4 IS NOT NULL
            ORDER BY 1, 2, 3, 4, T0EpochSec
        """).fetchall()
        grps: Dict[tuple, list] = {}
        lt: Dict[tuple, float] = {}
        for row in raw_c:
            k = (row[0], row[1], row[2], row[3])
            if k not in lt or (row[5] - lt[k]) >= h_sec:
                grps.setdefault(k, []).append(row)
                lt[k] = row[5]
        for k, lst in grps.items():
            if len(lst) < 200:
                continue
            rb = np.array([x[6] for x in lst if x[6] is not None], dtype=np.float64)
            gb = np.array([x[7] for x in lst if x[7] is not None], dtype=np.float64)
            mfe = np.array([x[8] for x in lst if x[8] is not None], dtype=np.float64)
            mae = np.array([x[9] for x in lst if x[9] is not None], dtype=np.float64)
            mb = float(np.mean(rb))
            se = float(np.std(rb, ddof=1)) / math.sqrt(len(rb))
            gmb = float(np.mean(gb))
            gse = float(np.std(gb, ddof=1)) / math.sqrt(len(gb))
            wr, _, _ = wilson_ci(int(np.sum(rb > 0)), len(rb))
            gwr, _, _ = wilson_ci(int(np.sum(gb > 0)), len(gb))
            by_y_g = {}
            for x in lst:
                if x[7] is not None:
                    by_y_g.setdefault(x[4], []).append(x[7])
            ym = [float(np.mean(v)) for v in by_y_g.values() if len(v) >= 5]
            combo_rows.append({
                "Horizon": h,
                "PatternType": k[0],
                "Direction": k[1],
                "PivotScale": k[2],
                "H4TrendAlign": k[3],
                "N_NonOverlap": len(rb),
                "NetMeanReturn_Bps": _fmt(mb, 3),
                "NetCI95_Low_Bps": _fmt(mb - 1.959964 * se, 3),
                "NetCI95_High_Bps": _fmt(mb + 1.959964 * se, 3),
                "GrossMeanReturn_Bps": _fmt(gmb, 3),
                "GrossCI95_Low_Bps": _fmt(gmb - 1.959964 * gse, 3),
                "GrossCI95_High_Bps": _fmt(gmb + 1.959964 * gse, 3),
                "NetWinRate_Pct": _fmt(100.0 * wr, 2),
                "GrossWinRate_Pct": _fmt(100.0 * gwr, 2),
                "MFE_MAE_Ratio": _fmt(float(np.mean(mfe)) / float(np.mean(mae)), 4),
                "GrossYearsPositive": sum(1 for v in ym if v > 0),
                "YearsEvaluated": len(ym),
            })
    combo_rows.sort(key=lambda x: (x["Horizon"], -float(x["GrossMeanReturn_Bps"])))
    write_csv(out_dir / "divergence_best_worst_combinations.csv", combo_rows)

    c60 = [r for r in combo_rows if r["Horizon"] == "60m"]
    c240 = [r for r in combo_rows if r["Horizon"] == "240m"]
    summary = {
        "divergence_candidates_total": dc_total,
        "market_edge_total_rows": me_total,
        "spread_vs_t0atr4_diagnostic": spread_atr_diag,
        "horizons_8_summary": horizon_control_rows,
        "top5_best_combinations_60m_nonoverlap": c60[:5],
        "top5_worst_combinations_60m_nonoverlap": c60[-5:],
        "top5_best_combinations_240m_nonoverlap": c240[:5],
        "top5_worst_combinations_240m_nonoverlap": c240[-5:],
    }
    with open(out_dir / "part2_divergence_summary.json", "w", encoding="utf-8") as jf:
        json.dump(summary, jf, indent=2)
    return summary


def main() -> int:
    verify_mq5_untouched()
    ap = argparse.ArgumentParser()
    ap.add_argument("--file2-root", type=Path, default=FILE2_ROOT_DEFAULT)
    ap.add_argument("--out-dir", type=Path, default=OUT_DIR_DEFAULT)
    args = ap.parse_args()
    s = run_part2(args.file2_root, args.out_dir)
    print(json.dumps({
        "dc_total": s["divergence_candidates_total"],
        "me_total": s["market_edge_total_rows"],
        "spread_vs_atr4": s["spread_vs_t0atr4_diagnostic"],
        "top3_60m": s["top5_best_combinations_60m_nonoverlap"][:3],
        "worst3_60m": s["top5_worst_combinations_60m_nonoverlap"][-3:],
        "top3_240m": s["top5_best_combinations_240m_nonoverlap"][:3],
        "worst3_240m": s["top5_worst_combinations_240m_nonoverlap"][-3:],
    }, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
