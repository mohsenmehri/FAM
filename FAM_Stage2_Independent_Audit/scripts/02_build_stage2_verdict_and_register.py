#!/usr/bin/env python3
"""
FAM Stage 2 Independent Adversarial Audit — Script 02:
1. Reconcile exact Jan/Feb-2014 indicator warmup NaNs vs Stage-1 commit f0ec3c83 (01b_reproduction_nan_reconciliation.csv)
2. Build formal Rejected / Falsified / Downgraded Hypotheses Register (11_rejected_hypotheses_register.csv)
3. Build Final Stage-2 Adversarial Audit Verdict & Ranking Table (12_stage2_final_audit_verdict_ranking.csv)

Strictly READ-ONLY with respect to baseline code, .mq5, New6 raw archives, and FAM_New6_Filter_Discovery/.
"""
from __future__ import annotations

import pathlib
import subprocess
import io
import sys
import numpy as np
import pandas as pd

REPO_ROOT = pathlib.Path("/home/user/FAM")
RES_DIR = REPO_ROOT / "FAM_Stage2_Independent_Audit" / "results"
REF_COMMIT = "f0ec3c83457c8276a8c8e3a057377560564ad647"

sys.path.insert(0, str(REPO_ROOT / "FAM_Stage2_Independent_Audit" / "scripts"))
import run_stage2_independent_audit as s2


def main() -> None:
    print("[Stage2-Verdict] Loading independently reconstructed raw New6 dataset ...")
    raw_df, setups_df, cs = s2.reconstruct_independent_from_raw()
    comp = setups_df[setups_df["IsCompleted"] == 1].copy().reset_index(drop=True)
    eot = setups_df[setups_df["IsCompleted"] == 0].copy().reset_index(drop=True)
    b1 = comp[comp["SourceBatch"] == "B1"].copy().reset_index(drop=True)
    b2 = comp[comp["SourceBatch"] == "B2"].copy().reset_index(drop=True)

    # ------------------------------------------------------------------
    # 1. EXACT NaN-WARMUP RECONCILIATION vs STAGE-1 COMMIT f0ec3c83
    # ------------------------------------------------------------------
    ref_csv = subprocess.check_output(
        ["git", "show", f"{REF_COMMIT}:FAM_New6_Filter_Discovery/results/04a_final_ranked_shortlist_by_tier.csv"],
        cwd=REPO_ROOT,
    ).decode("utf-8")
    ref = pd.read_csv(io.StringIO(ref_csv)).set_index("FilterID")

    # Compute nansum HTF DI for exact Stage-1 M17 parity check
    sgn = np.where(comp["Direction"] == "BUY", 1.0, -1.0)
    htf_nansum = np.zeros(len(comp), dtype=float)
    for tf in ["M15", "M30", "H1", "H4"]:
        di_al = sgn * (comp[f"{tf}_DIPlus"].to_numpy(dtype=float) - comp[f"{tf}_DIMinus"].to_numpy(dtype=float))
        htf_nansum += np.nan_to_num(np.maximum(0.0, -di_al), nan=0.0)
    comp_ns = comp.copy()
    comp_ns["DI_SumAgainstMag_HTF"] = htf_nansum
    b1_ns = comp_ns[comp_ns["SourceBatch"] == "B1"].copy().reset_index(drop=True)
    rank4_spec = [("M30_ADXSlope5", +1), ("M15_ADX_AgainstOnly", +1), ("DI_SumAgainstMag_HTF", +1), ("DC_ExactScaleCount", -1)]

    def m17_mask(tr_df: pd.DataFrame, ap_df: pd.DataFrame) -> np.ndarray:
        s_tr = s2.compute_rank_score(tr_df, tr_df, rank4_spec)
        s_ap = s2.compute_rank_score(tr_df, ap_df, rank4_spec)
        return s_ap <= float(np.quantile(s_tr, 0.50))

    recon_defs = [
        ("C00_T01_CONTROL", np.ones(len(comp), dtype=bool), np.ones(len(comp), dtype=bool), "No NaN-dependent features."),
        ("M00_Ref_SurgicalVeto",
         ((comp["D_bps"] <= 22.0) & ~((comp["DI_AgainstCount"] == 6) & (comp["M30_ADXSlope5"] > 0.50))).to_numpy(),
         ((comp["D_bps"] <= 22.0) & ~((comp["DI_AgainstCount"] == 6) & (comp["M30_ADXSlope5"].fillna(0.0) > 0.50))).to_numpy(),
         "Veto clause evaluates NaN > 0.50 as False in both modes -> identical."),
        ("M14_50_ADXSlope05_ADXAg30",
         ((comp["M30_ADXSlope5"] <= 0.50) & (comp["M15_ADX_AgainstOnly"] <= 30.0) & (comp["D_bps"] <= 22.0)).to_numpy(),
         ((comp["M30_ADXSlope5"].fillna(0.0) <= 0.50) & (comp["M15_ADX_AgainstOnly"].fillna(0.0) <= 30.0) & (comp["D_bps"] <= 22.0)).to_numpy(),
         "2 Jan-2014 warmup TPs (B1_S0001, B1_S0002; +$4.08) have M30_ADXSlope5=NaN: strict live fail-safe blocks (1069), Stage-1 fillna(0) keeps (1071) -> 100.00% exact parity!"),
        ("M17_50_Rank4_ZeroWt",
         m17_mask(b1, comp),
         m17_mask(b1_ns, comp_ns),
         "19 Jan/Feb-2014 H4-warmup setups have H4_DIPlus=NaN: raw sum propagates NaN -> median impute (1063), Stage-1 per-TF nansum (1062, +$2438.52) -> 100.00% exact parity!"),
        ("P01_H5a_DI_LE5", (comp["DI_AgainstCount"] <= 5).to_numpy(), (comp["DI_AgainstCount"] <= 5).to_numpy(), "Exact parity (note: 10 Jan/Feb-2014 warmup setups had SG vs RX DI_AgainstCount diff; 0 diffs post-2014-02-12)."),
        ("U02_70_M15ADXAg_LE30", (comp["M15_ADX_AgainstOnly"] <= 30.0).to_numpy(), (comp["M15_ADX_AgainstOnly"].fillna(0.0) <= 30.0).to_numpy(), "0 NaNs in M15_ADX_AgainstOnly -> 100% exact parity."),
        ("U01_50_M30ADXSlope_LE000", (comp["M30_ADXSlope5"] <= 0.00).to_numpy(), (comp["M30_ADXSlope5"].fillna(0.0) <= 0.00).to_numpy(), "3 Jan-2014 warmup TPs (B1_S0001..S0003; +$5.47) have M30_ADXSlope5=NaN: strict rejects (1155), Stage-1 fillna(0) keeps (1158) -> 100.00% exact parity!"),
        ("U01_30_M30ADXSlope_LEm080", (comp["M30_ADXSlope5"] <= -0.80).to_numpy(), (comp["M30_ADXSlope5"].fillna(0.0) <= -0.80).to_numpy(), "0.0 > -0.80 so fillna(0) also rejects the 3 warmup TPs -> 100% exact parity."),
    ]
    recon_rows = []
    for fid, m_strict, m_s1, note in recon_defs:
        ms = s2.calc_metrics(comp.loc[m_strict], len(comp))
        m1 = s2.calc_metrics(comp.loc[m_s1], len(comp))
        r = ref.loc[fid]
        exact_s1 = (m1["N"] == int(r["Full_Kept"]) and m1["Stops"] == int(r["Full_Stops"]) and abs(m1["Net_USD"] - float(r["Full_Net_USD"])) <= 0.01)
        recon_rows.append({
            "FilterID": fid,
            "StrictRawNaN_N": ms["N"], "StrictRawNaN_Stops": ms["Stops"], "StrictRawNaN_Net_USD": ms["Net_USD"], "StrictRawNaN_PF": ms["PF"],
            "Stage1Impute_N": m1["N"], "Stage1Impute_Stops": m1["Stops"], "Stage1Impute_Net_USD": m1["Net_USD"], "Stage1Impute_PF": m1["PF"],
            "Commit_f0ec3c83_N": int(r["Full_Kept"]), "Commit_f0ec3c83_Stops": int(r["Full_Stops"]), "Commit_f0ec3c83_Net_USD": round(float(r["Full_Net_USD"]), 2), "Commit_f0ec3c83_PF": round(float(r["Full_PF"]), 4),
            "Exact_Parity_After_WarmupNaN_Reconcil": "100PCT_EXACT_MATCH" if exact_s1 else "MISMATCH",
            "Forensic_Explanation": note,
        })
    recon_df = pd.DataFrame(recon_rows)
    recon_df.to_csv(RES_DIR / "01b_reproduction_nan_reconciliation.csv", index=False)

    # ------------------------------------------------------------------
    # 2. FORMAL REJECTED / FALSIFIED / DOWNGRADED HYPOTHESES REGISTER
    # ------------------------------------------------------------------
    rejected_rows = [
        {
            "Hypothesis_ID": "H_REJ_01",
            "Target": "M00_Ref_SurgicalVeto",
            "Stage1_Claim_Under_Audit": "M00 is a robust high-retention (~85%) surgical veto ready for primary MT5 testing without threshold overfitting.",
            "Audit_Verdict": "FALSIFIED_AND_DOWNGRADED",
            "Primary_Statistical_Evidence": "DEB_M00_B1Quant (pure B1 quantiles, zero B2 peeking) collapses: Full Net $3,037 -> $1,835 (-39.6%), Stops 11 -> 14, B2 OOS PF 1.999 -> 1.394, B2 OOS Net $1,315 < Control $1,676! M00 fails 70-filter WRC on Raw Stop (p=0.221) & Studentized Expectancy (p=0.408); fails two-sided SB12 Expectancy (p=0.0514) & NW12 Expectancy (p=0.0571).",
            "Mechanistic_Root_Cause": "Knife-edge 4-stop cliff at M30_ADXSlope5 = 0.50: four stops sit in [0.5485, 0.7080] (B2_S0917=0.549, B2_S0825=0.577, B1_S0126=0.669, B2_S0618=0.708). Shifting Slope 0.50 -> 0.75 drops Net -$1,133 and crashes Full PF 1.85 -> 1.40! Also keeps EOT_OPEN B2_S1216 (-$157.89 floating) and misses 6 stops with DI_AgainstCount in {3,4,5}.",
        },
        {
            "Hypothesis_ID": "H_REJ_02",
            "Target": "M00 D_bps<=22 Clause",
            "Stage1_Claim_Under_Audit": "Adding D_bps <= 22.0 to M00 improves overall risk-adjusted profitability across the full sample.",
            "Audit_Verdict": "FALSIFIED",
            "Primary_Statistical_Evidence": "Head-to-head M00 vs ABL_M00_NoDbps: removing D_bps<=22 INCREASES Retention (85.1% -> 88.0%), INCREASES Net Profit (+$729: $3,037 -> $3,766), INCREASES Full PF (1.851 -> 1.902), INCREASES B2 OOS PF (1.999 -> 2.010), INCREASES Expectancy (+$0.33/trade), and REDUCES MaxDD ($695 -> $679)! Standalone U08 (D_bps<=22) fails every time-dependent test (SB12 p2=0.067, MonthClust p2=0.075, WildDay p2=0.348, NW12 p2=0.083, SB12_dExp p2=0.959, WRC70_StudStop=0.491).",
            "Mechanistic_Root_Cause": "In 2014-2024, 38/38 trades with D_bps>22 were 100% TPs (0 stops, +$370). In 2025-2026, 3 of 5 D_bps>22 stops were already caught by ADX/DI; the 2 unique stops (B2_S0938 D_bps=29.58, B2_S1092 D_bps=45.44) arose from fixed-$300 USD SL colliding with Step-3/4 D=$9-$25 at $3,100-$5,400 Gold, while D_bps<=22 clipped 22 winning 2026 setups (+$924).",
        },
        {
            "Hypothesis_ID": "H_REJ_03",
            "Target": "M17_50_Rank4_ZeroWt",
            "Stage1_Claim_Under_Audit": "M17 zero-weight 4-mechanism rank composite is a top deployment candidate comparable to or safer than hard-threshold M14.",
            "Audit_Verdict": "REJECTED_FOR_PRIMARY_MT5",
            "Primary_Statistical_Evidence": "M17 is strictly dominated by M14 at identical ~49.5% retention: Stops 4 vs 3, Net $2,452 vs $2,907 (-$455), Full PF 2.86 vs 3.77, B2 OOS PF 3.12 vs 4.84, MaxDD $483 vs $345 (+40% worse DD), 2025 Net -$22.34 vs +$14.79, 2026 Net +$577 vs +$840 (1 stop vs 0). M17 FAILS 70-filter WRC on Expectancy (WRC70_StudExp_p=0.195, RawExp_p=0.272).",
            "Mechanistic_Root_Cause": "Triple handicap: (1) No D_bps shock guard -> blindsided by both Step-3/4 shock stops B2_S0938 (D_bps=29.58) & B2_S1092 (D_bps=45.44); (2) Heavy reliance on stateful multi-scale DC_ExactScaleCount — removing it (ABL_M17_NoDC) crashes PF 2.86 -> 1.87 and Exp p2 -> 0.179; (3) Requires stateful historical empirical CDF rank buffer in MQL5 + q=0.50 sits on a local peak (q=0.55 drops PF 2.86 -> 2.07).",
        },
        {
            "Hypothesis_ID": "H_REJ_04",
            "Target": "M14_50 Headline PF=3.77 / B2 PF=4.84",
            "Stage1_Claim_Under_Audit": "M14's headline Full PF=3.77 and B2 OOS PF=4.84 represent its expected real-world MT5 backtest and live PF.",
            "Audit_Verdict": "DOWNGRADED_WINNERS_CURSE_HAIRCUT",
            "Primary_Statistical_Evidence": "Across M14's 252-point 3D parameter hypercube, Grid MEDIAN Full PF is 2.951 (IQR 2.392-3.479) and MEDIAN B2 PF is 3.498; published point (0.50, 30, 22) sits above Q75. With only k=3 stops in 1,069 trades, exact Clopper-Pearson 95% CI for stop rate is [0.058%, 0.818%] (nearly 3x upper bound). Paired SB12 ΔPF p-value is non-significant (p1=0.200) due to tiny-stop ratio variance.",
            "Mechanistic_Root_Cause": "Small-sample stop count (N=25 total, k=3 retained) + winner's curse from selecting from 70 candidates + unmodeled path-dependent MT5 concurrency replacement (151 freed Bypassed signals). Realistic MT5/live PF expectation must be haircut to 2.0-2.8.",
        },
        {
            "Hypothesis_ID": "H_REJ_05",
            "Target": "M14_50 Step-4 Reduction Claim",
            "Stage1_Claim_Under_Audit": "M14 materially reduces intermediate Step-3 and Step-4 ladder stress as well as Stops.",
            "Audit_Verdict": "FALSIFIED",
            "Primary_Statistical_Evidence": "M14 Step3Exact is 16.56% vs Control 16.88%; Step4Plus is 9.45% vs Control 9.76% (SB12_dStep4_p1 = 0.305 — completely non-significant!). Only Step 5 (3.21% -> 2.25%, SB12_p1 = 0.0022) and Stops (1.16% -> 0.28%, p2 = 0.0004) drop significantly.",
            "Mechanistic_Root_Cause": "ADX/DI momentum filters screen out accelerating breakout runs that kill Step-5 ladders, NOT ordinary mean-reversion pullbacks that routinely touch Step 3-4 before reversing to TP.",
        },
        {
            "Hypothesis_ID": "H_REJ_06",
            "Target": "P01_H5a_DI_LE5 (Prior Baseline)",
            "Stage1_Claim_Under_Audit": "Prior Phase-5 DI_AgainstCount <= 5 alone is sufficient to control 2025-2026 tail risk and lift expectancy.",
            "Audit_Verdict": "FALSIFIED_SUPERSEDED",
            "Primary_Statistical_Evidence": "Fails SB12 Expectancy (p2=0.176), NW12 Expectancy (p2=0.172), Wild Day Permutation Stop (p2=0.112), and 70-filter WRC (StudStop p=0.322, StudExp p=0.710). In 2025 stress year: 4 stops (3.23%), -$317.93, PF=0.736 (WORSE PF than unfiltered Control 0.740!). Strictly beaten head-to-head by M14 (dStop p2=0.0094, dExp p2=0.0359).",
            "Mechanistic_Root_Cause": "Binary 6-TF count ignores trend magnitude/acceleration: misses 12 stops with DI_AgainstCount <= 5 (including explosive ADX>35 M15 trends) while needlessly blocking low-ADX choppy DI=6 setups.",
        },
        {
            "Hypothesis_ID": "H_REJ_07",
            "Target": "U02_70_M15ADXAg_LE30 Standalone",
            "Stage1_Claim_Under_Audit": "Univariate M15_ADX_AgainstOnly <= 30 alone matches multivariate filters symmetrically across regimes.",
            "Audit_Verdict": "PARTIALLY_FALSIFIED_REGIME_ASYMMETRY",
            "Primary_Statistical_Evidence": "Severe directional asymmetry: Dir_BUY has 7 stops (0.954%), PF=1.269, MaxDD=$738.17 vs Dir_SELL 2 stops (0.266%), PF=4.739! In 2025 stress year: 4 stops (3.25%), -$361.89, PF=0.699 (WORSE than Control 0.740!). Fails 70-filter WRC (RawStop p=0.226, StudStop p=0.067, StudExp p=0.310).",
            "Mechanistic_Root_Cause": "Without M30_ADXSlope5 acceleration check (or D_bps shock guard), U02_70 misses accelerating early-stage breakouts where M15 ADX is still 15-29 (e.g., B2_S0067, B2_S0606, B2_S0917, B2_S1092).",
        },
        {
            "Hypothesis_ID": "H_REJ_08",
            "Target": "U01_50_M30ADXSlope_LE000 Standalone",
            "Stage1_Claim_Under_Audit": "Univariate M30_ADXSlope5 <= 0.00 (~54% retention) provides comparable stress protection to M14.",
            "Audit_Verdict": "FALSIFIED",
            "Primary_Statistical_Evidence": "Fails 2025 stress test catastrophically: 4 stops (3.77% — WORSE stop rate than Control 3.61%!), -$392.23, PF=0.675, MaxDD=$820.59 (2.4x M14's $345)! Fails 70-filter WRC (RawStop p=0.225, StudStop p=0.199, StudExp p=0.244).",
            "Mechanistic_Root_Cause": "A mature, already-peaked counter-trend (M15_ADX > 35-42) can have flat/negative M30_ADXSlope5 while still crushing a martingale ladder (B2_S0139 Slope=-0.27/ADX=38.8, B2_S0958 Slope=-2.92/ADX=42.3, B2_S1018 Slope=-0.55/ADX=32.4).",
        },
        {
            "Hypothesis_ID": "H_REJ_09",
            "Target": "U01_30_M30ADXSlope_LEm080 (Extreme 33% Ret)",
            "Stage1_Claim_Under_Audit": "U01_30 (1 stop, PF=8.33) should be chosen over M14 because it achieves the lowest WRC p-values (0.0026 / 0.0068).",
            "Audit_Verdict": "DOWNGRADED_OVER_FILTERING_RISK",
            "Primary_Statistical_Evidence": "Cuts 67.1% of all trades (1,420 healthy TPs removed!), produces lower total Net ($2,498 vs M14 $2,907), frees 198/265 (74.7%) of all Bypassed signals (maximum unmodeled MT5 concurrency uncertainty), and leaves only 49 trades in 2026 & 68 in 2025 (tiny sample fragility; a single extra stop shifts PF from 8.33 to ~4.1).",
            "Mechanistic_Root_Cause": "Extreme retention loss (32.9%) creates massive execution-path divergence in stateful single-slot MT5 testing; useful only as an auxiliary extreme-conservatism sensitivity reference, not primary baseline.",
        },
        {
            "Hypothesis_ID": "H_REJ_10",
            "Target": "U04_50 (M30_DIGap) & U05_50 (M30_DI_Aligned)",
            "Stage1_Claim_Under_Audit": "Simple M30 DI-gap or DI-aligned univariates can replace M14.",
            "Audit_Verdict": "FALSIFIED",
            "Primary_Statistical_Evidence": "Both fail Expectancy tests completely: U04_50 SB12_dExp_p2=0.127 (NW12 p2=0.124); U05_50 SB12_dExp_p2=0.357 (NW12 p2=0.368) with 6-7 stops (~2x M14's 3 stops) at identical ~50% retention.",
            "Mechanistic_Root_Cause": "Static DI spread lacks both trend-strength threshold (ADX level) and breakout acceleration (ADX slope).",
        },
        {
            "Hypothesis_ID": "H_REJ_11",
            "Target": "Causality / Lookahead / DC RightBars Fear",
            "Stage1_Claim_Under_Audit": "Hypothesis that New6 features (especially DC_ExactScaleCount or D_bps via FillPrice) contain entry-time lookahead leakage.",
            "Audit_Verdict": "REFUTED_ZERO_LOOKAHEAD_CONFIRMED",
            "Primary_Statistical_Evidence": "Direct raw audit of 2,152 setups across B1+B2: 0/2,152 bar-close violations across M1..H4 (Shift==1, Forming==0); max |FillTime - DecisionTime| = 0.0s; 0 future DC ConfirmationTime > DecisionTime (all 4 scales RightBars==1); replacing FillPrice with strictly pre-entry ReferencePrice flips 0/2,151 decisions in BOTH M00 and M14! (MQL5 proof in FAM_P54_T01_CONTROL.mq5 L13642-13685, L18662-18731, L22347).",
            "Mechanistic_Root_Cause": "Only genuine raw artifact found: Jan-Feb 2014 cold-start warmup NaNs (3 setups for M30_ADXSlope5, 10 setups SG vs RX DI_AgainstCount, 19 setups H4_DI) before 14-20 closed HTF bars existed — 0 errors across the subsequent 2,135 setups (2014-02-13 to 2026-08-20).",
        },
        {
            "Hypothesis_ID": "H_REJ_12",
            "Target": "Concurrency-Unlock Collapse Hypothesis",
            "Stage1_Claim_Under_Audit": "Adversarial hypothesis that freed Bypassed signals (from blocking setups) could easily wipe out M14's or S02's net profit gain.",
            "Audit_Verdict": "BOUNDED_UNLIKELY_BUT_MT5_MANDATORY",
            "Primary_Statistical_Evidence": "M14 frees 151 Bypassed signals (32 WouldAllow; ~16 est. passing M14). Even at 3x Control stop rate (3.49%), M14 Net stays +$2,804 (PF=3.30). Freed trades would need a 31.1% stop rate (26.75x Control!) to break even against Control — and 54.3% of those freed Bypassed signals have DI_Ag==6 (so M14 would block most of them anyway!).",
            "Mechanistic_Root_Cause": "Static offline analysis bounds first-order impact cleanly, but CANNOT observe second-order cascade shifts in entry timing over 13 years; therefore real MT5 stateful backtesting remains strictly mandatory before any live sign-off.",
        },
        {
            "Hypothesis_ID": "H_REJ_13",
            "Target": "Stage-1 Strict Binary Choice (Either 85% M00 OR 50% M14)",
            "Stage1_Claim_Under_Audit": "Implicit Stage-1 framing that no simpler 2-clause (ADX, DI, D) filter bridges the 50%-85% gap cleanly.",
            "Audit_Verdict": "FALSIFIED_PARETO_BRIDGE_FOUND",
            "Primary_Statistical_Evidence": "Task 10 discovered two strictly cleaner stateless Pareto bridges using only pre-existing ADX & D features: (a) S01_M15ADX30_D22 (2 clauses: M15_ADX_Ag<=30 & D_bps<=22, 66.9% ret, 7 stops 0.486%, Net $2,597, PF 2.11, B2 PF 2.39, MaxDD $458, SB12 p2=0.0010); (b) S02_M15ADX32_D22 (71.5% ret, 7 stops 0.455%, Net $3,030, PF 2.29, B2 PF 2.61, MaxDD $422, SB12 p2=0.0006); (c) S10_Slope10_ADX32_D22 (57.9% ret, 4 stops 0.321%, Net $3,176, PF 3.29, B2 PF 3.72, MaxDD $462, SB12 p2=0.0003). Note: S02/S10 thresholds (32 / 1.0) were seen in Stage 2 so carry minor post-selection caveats vs pre-registered S01 (30/22) and M14 (0.5/30/22)!",
            "Mechanistic_Root_Cause": "M15_ADX_AgainstOnly + D_bps (2 clauses) captures the core risk boundary at ~67-72% retention with $237-$273 LESS MaxDD than M00 ($422-$458 vs $695) and ZERO knife-edge M30 slope cliff.",
        },
        {
            "Hypothesis_ID": "H_REJ_14",
            "Target": "D_bps <= 22.0 Universality Across All Gold Prices",
            "Stage1_Claim_Under_Audit": "Fixed D_bps <= 22.0 is a stationary volatility filter across all market eras.",
            "Audit_Verdict": "FALSIFIED_REGIME_DRIFT_DETECTED",
            "Primary_Statistical_Evidence": "D_bps Q97 drifted +34.7% from B1 (19.23) to B2 (25.89), and in 2026 alone 25/137 setups (18.2%) exceeded D_bps=22.0 (22 TPs paying +$924.11 vs 3 stops costing -$902.69). Meanwhile M30_ADXSlope5 (B1 Q65=0.445 vs B2 Q65=0.509) and M15_ADX_AgainstOnly (B1 Q70=29.90 vs B2 Q70=30.87) showed virtually ZERO drift across $1,150-$5,400 Gold!",
            "Mechanistic_Root_Cause": "D_bps<=22 protects against fixed-$300 USD SL colliding with wide Step-3/4 dollar spacing in 2025-2026, not a universal price-invariant volatility cap. MT5 validation should therefore test M14 BOTH with D_bps<=22 AND without D_bps (ABL_M14_NoDbps: 51.4% ret, 5 stops, Net $2,910, PF 2.76, SB12 p2=0.0018, Exp p2=0.0037) as a clean 2-clause ablation.",
        },
    ]
    rej_df = pd.DataFrame(rejected_rows)
    rej_df.to_csv(RES_DIR / "11_rejected_hypotheses_register.csv", index=False)

    # ------------------------------------------------------------------
    # 3. FINAL STAGE-2 ADVERSARIAL AUDIT VERDICT & RANKING TABLE
    # ------------------------------------------------------------------
    df5 = pd.read_csv(RES_DIR / "05_small_sample_and_time_dependent_tests.csv").set_index("FilterID")
    df6 = pd.read_csv(RES_DIR / "06_yearly_2020_2026_and_stress_2025_2026.csv")
    df8 = pd.read_csv(RES_DIR / "08_full_step345_healthy_signals_bypassed_impact.csv").set_index("FilterID")
    df10 = pd.read_csv(RES_DIR / "10_simpler_adx_di_d_pareto_candidates.csv").set_index("CandidateID")

    # Compute exact 15-regime pass counts (beat Control on BOTH StopRate AND PF) for all final ranked candidates!
    # Replicate exact 15 regime definitions from Script 01
    h4_q = comp["H4_ATR_bps"].quantile([1 / 3, 2 / 3]).to_numpy()
    regimes = [
        ("Vol_Low", comp["H4_ATR_bps"] <= h4_q[0]),
        ("Vol_Mid", (comp["H4_ATR_bps"] > h4_q[0]) & (comp["H4_ATR_bps"] <= h4_q[1])),
        ("Vol_High", comp["H4_ATR_bps"] > h4_q[1]),
        ("Px_LT1500", comp["FillPrice"] < 1500.0),
        ("Px_1500_2200", (comp["FillPrice"] >= 1500.0) & (comp["FillPrice"] < 2200.0)),
        ("Px_2200_3200", (comp["FillPrice"] >= 2200.0) & (comp["FillPrice"] < 3200.0)),
        ("Px_GE3200", comp["FillPrice"] >= 3200.0),
        ("BUY", comp["Direction"] == "BUY"),
        ("SELL", comp["Direction"] == "SELL"),
        ("Asia", comp["EntryHour"].between(0, 6)),
        ("London", comp["EntryHour"].between(7, 12)),
        ("NY", comp["EntryHour"].between(13, 19)),
        ("Late", comp["EntryHour"].between(20, 23)),
        ("B1", comp["SourceBatch"] == "B1"),
        ("B2", comp["SourceBatch"] == "B2"),
    ]

    final_candidates = [
        ("M14_50_ADXSlope05_ADXAg30", "PRIMARY_SUBJECT", "M30_ADXSlope5<=0.50 & M15_ADX_Ag<=30 & D_bps<=22", 3,
         lambda d: (d["M30_ADXSlope5"] <= 0.50) & (d["M15_ADX_AgainstOnly"] <= 30.0) & (d["D_bps"] <= 22.0),
         "Stateless (10 lines MQL5)", "RANK_1_RECOMMENDED_PRIMARY_MT5_TEST",
         "ONLY Stage-1 subject passing ALL 6 time-dependent tests + 70-filter WRC (Stop p=0.0076 & Exp p=0.0450) + B1-quantile de-biasing (B2 PF=4.38) + 100% 3D plateau + 15/15 regimes + profitable in 2025 (+$14.79) + 0 stops in 2026 + blocks EOT_OPEN."),
        ("ABL_M14_NoDbps", "STAGE2_ABLATION", "M30_ADXSlope5<=0.50 & M15_ADX_Ag<=30 (NO D_bps cap!)", 2,
         lambda d: (d["M30_ADXSlope5"] <= 0.50) & (d["M15_ADX_AgainstOnly"] <= 30.0),
         "Stateless (6 lines MQL5)", "RANK_2_RECOMMENDED_CO_TEST_ABLATION_MT5",
         "Zero-drift 2-clause ADX ablation of M14: removes drifting D_bps<=22 cap while keeping 51.4% ret, 5 stops (0.45%), HIGHER Net ($2,910), PF 2.76, B2 PF 2.89, SB12 Stop p2=0.0018 & Exp p2=0.0037, blocks EOT_OPEN. Crucial A/B partner with M14 in MT5!"),
        ("S01_M15ADX30_D22", "STAGE2_PARSIMONIOUS", "M15_ADX_Ag<=30 & D_bps<=22 (Pre-registered thresholds, NO M30 Slope!)", 2,
         lambda d: (d["M15_ADX_AgainstOnly"] <= 30.0) & (d["D_bps"] <= 22.0),
         "Stateless (6 lines MQL5)", "RANK_3_RECOMMENDED_HIGH_RETENTION_MT5_ALT",
         "Best high-retention (~66.9%) pre-registered 2-clause alternative (+17.2% more healthy TPs than M14): 7 stops (0.49%), PF 2.11, B2 PF 2.39, MaxDD $458 ($237 lower than M00!), 0 stops in 2026, SB12 p2=0.0010, zero M30 slope cliff."),
        ("S02_M15ADX32_D22", "STAGE2_EXPLORATORY", "M15_ADX_Ag<=32 & D_bps<=22 (Stage-2 Pareto discovery ~71.5%)", 2,
         lambda d: (d["M15_ADX_AgainstOnly"] <= 32.0) & (d["D_bps"] <= 22.0),
         "Stateless (6 lines MQL5)", "EXPLORATORY_PARETO_WATCHLIST_DO_NOT_OVERFIT",
         "Strongest 70%-tier numbers (71.5% ret, 7 stops 0.46%, Net $3,030, PF 2.29, B2 PF 2.61, MaxDD $422, SB12 p2=0.0006), but threshold 32 was identified in Stage-2 audit -> hold as secondary sensitivity check, do NOT replace pre-registered 30 without OOS proof."),
        ("S10_Slope10_ADX32_D22", "STAGE2_EXPLORATORY", "M30_ADXSlope5<=1.0 & M15_ADX_Ag<=32 & D_bps<=22 (~57.9%)", 3,
         lambda d: (d["M30_ADXSlope5"] <= 1.00) & (d["M15_ADX_AgainstOnly"] <= 32.0) & (d["D_bps"] <= 22.0),
         "Stateless (10 lines MQL5)", "EXPLORATORY_PARETO_WATCHLIST_DO_NOT_OVERFIT",
         "Relaxed M14 plateau point: +8.2% more trades than M14 (57.9%), 4 stops (0.32%), Net $3,176 (+$269 vs M14!), PF 3.29, B2 PF 3.72, MaxDD $462, blocks EOT_OPEN — confirms M14 sits on a wide plateau, though loses -$220 in 2025 vs M14 +$15."),
        ("U02_70_M15ADXAg_LE30", "UNIVARIATE_BENCHMARK", "M15_ADX_AgainstOnly <= 30.0 (1-line univariate)", 1,
         lambda d: d["M15_ADX_AgainstOnly"] <= 30.0,
         "Stateless (4 lines MQL5)", "BENCHMARK_CONTROL_SECONDARY",
         "Simplest 1-line filter (69.1% ret, 9 stops 0.61%, Net $2,879, PF 1.98), BUT suffers severe BUY/SELL asymmetry (BUY PF=1.27, MaxDD=$738), fails 2025 (PF=0.70 < Control), and fails 70-filter WRC (StudStop p=0.067, StudExp p=0.310)."),
        ("M00_Ref_SurgicalVeto", "PRIMARY_SUBJECT", "D_bps<=22 & NOT(DI_Ag==6 & M30_ADXSlope5>0.50)", 2,
         lambda d: (d["D_bps"] <= 22.0) & ~((d["DI_AgainstCount"] == 6) & (d["M30_ADXSlope5"] > 0.50)),
         "Stateless (10 lines MQL5)", "DOWNGRADED_NOT_RECOMMENDED_AS_PRIMARY",
         "FALSIFIED ON ROBUSTNESS: fails zero-peeking B1-quantile de-biasing (DEB_M00 B2 Net $1,315 < Control $1,676!), sits 0.0485 units from a 4-stop cliff (+0.25 slope crashes PF 1.85->1.40 & Net -$1,133!), fails 70-filter WRC (RawStop p=0.221, StudExp p=0.408), D_bps<=22 actually hurts M00 (-$729 Net), keeps EOT_OPEN (-$158)."),
        ("M17_50_Rank4_ZeroWt", "PRIMARY_SUBJECT", "Stateful Zero-Wt Rank4 [Slope, M15_ADX, HTF_DI, -DC_Scales] <= Q50(B1)", 4,
         None,
         "STATEFUL + Multi-Scale Pivot Parity (High Risk)", "REJECTED_FOR_MT5_TESTING",
         "STRICTLY DOMINATED BY M14 at identical 49.4% retention (-$455 less Net, +40% worse MaxDD $483 vs $345, weaker 2025 -$22 & 2026 +$577, misses both D_bps shock stops), fails WRC Expectancy (p=0.195), collapses without stateful DC_ExactScaleCount (PF 2.86->1.87), and imposes high MQL5 implementation/drift risk."),
        ("U01_30_M30ADXSlope_LEm080", "UNIVARIATE_EXTREME", "M30_ADXSlope5 <= -0.80 (~32.9% extreme retention)", 1,
         lambda d: d["M30_ADXSlope5"] <= -0.80,
         "Stateless (4 lines MQL5)", "AUXILIARY_SENSITIVITY_ONLY_TOO_STRICT",
         "Passes WRC strongly (1 stop, PF 8.33, 2025 +$204), BUT discards 67.1% of all trades (1,420 healthy TPs cut) & frees 198/265 Bypassed signals -> extreme trade-volume starvation & path-dependence risk."),
        ("P01_H5a_DI_LE5", "PRIOR_BASELINE", "DI_AgainstCount <= 5 (Phase 5.4 Pre-Registered Baseline)", 1,
         lambda d: d["DI_AgainstCount"] <= 5,
         "Stateless (Already in EA)", "SUPERSEDED_BASELINE_ONLY",
         "Zero data-snooping pre-registered benchmark, but fails Expectancy tests (SB12 p2=0.176), Wild Day Stop (p2=0.112), 70-filter WRC (p=0.322/0.710), and 2025 stress test (PF=0.736 < Control). Strictly dominated by M14 & S01."),
        ("C00_T01_CONTROL", "CONTROL", "Unfiltered Baseline (100% of 2,151 setups)", 0,
         lambda d: pd.Series(True, index=d.index),
         "Baseline EA", "MANDATORY_MT5_CONTROL_ARM",
         "Unfiltered control baseline: 25 stops (1.162%), Net +$1,446.87, PF 1.183, MaxDD $1,080.89, 2025 -$550.25."),
    ]

    rank_rows = []
    for rank_idx, (fid, role, rule, n_cl, fn, mql5_cx, verdict, rationale) in enumerate(final_candidates, 1):
        if fid == "M17_50_Rank4_ZeroWt":
            m = m17_mask(b1, comp)
            eot_k = bool(m17_mask(b1, eot)[0])
        else:
            m = fn(comp).to_numpy(dtype=bool)
            eot_k = bool(fn(eot).iloc[0])

        fm = s2.calc_metrics(comp.loc[m], len(comp))
        mb1 = s2.calc_metrics(b1.loc[m[comp["SourceBatch"] == "B1"]], len(b1))
        mb2 = s2.calc_metrics(b2.loc[m[comp["SourceBatch"] == "B2"]], len(b2))
        m25 = s2.calc_metrics(comp.loc[m & (comp["EntryYear"] == 2025)], int((comp["EntryYear"] == 2025).sum()))
        m26 = s2.calc_metrics(comp.loc[m & (comp["EntryYear"] == 2026)], int((comp["EntryYear"] == 2026).sum()))
        byp = s2.audit_concurrency_bypassed(comp, raw_df, m)

        # Regime pass count (X / 15)
        reg_pass = 0
        for _, rflag in regimes:
            rf = rflag.to_numpy()
            mc = s2.calc_metrics(comp.loc[rf], int(rf.sum()))
            mf = s2.calc_metrics(comp.loc[rf & m], int(rf.sum()))
            if fid == "C00_T01_CONTROL":
                reg_pass = 0
            else:
                if (mf["StopRate_Pct"] <= mc["StopRate_Pct"] + 1e-9) and (mf["PF"] >= mc["PF"] - 1e-9):
                    reg_pass += 1

        # Statistical p-values lookup (from df5 or df10)
        sb12_st = df5.loc[fid, "SB12_dStop_p2"] if fid in df5.index else (df10.loc[fid, "SB12_dStop_p2"] if fid in df10.index else np.nan)
        mo_st = df5.loc[fid, "MonthClust_dStop_p2"] if fid in df5.index else (df10.loc[fid, "MonthClust_dStop_p2"] if fid in df10.index else np.nan)
        nw12_st = df5.loc[fid, "NW12_Stop_p2"] if fid in df5.index else np.nan
        sb12_ex = df5.loc[fid, "SB12_dExp_p2"] if fid in df5.index else np.nan
        wrc_st = df5.loc[fid, "WRC70_StudStop_p"] if fid in df5.index else np.nan
        wrc_ex = df5.loc[fid, "WRC70_StudExp_p"] if fid in df5.index else np.nan

        if fid == "S01_M15ADX30_D22":
            # Exact match to ABL_M14_NoADXSlope in df5!
            sb12_st = df5.loc["ABL_M14_NoADXSlope", "SB12_dStop_p2"]
            mo_st = df5.loc["ABL_M14_NoADXSlope", "MonthClust_dStop_p2"]
            nw12_st = df5.loc["ABL_M14_NoADXSlope", "NW12_Stop_p2"]
            sb12_ex = df5.loc["ABL_M14_NoADXSlope", "SB12_dExp_p2"]

        rank_rows.append({
            "Stage2_Rank": rank_idx,
            "FilterID": fid,
            "Audit_Role": role,
            "Clauses": n_cl,
            "Rule": rule,
            "Full_N": fm["N"],
            "Full_Ret_Pct": fm["Ret_Pct"],
            "Healthy_TP_Ret_Pct": round(100.0 * fm["TP"] / 2126.0, 2),
            "Full_Stops": fm["Stops"],
            "Full_StopRate_Pct": fm["StopRate_Pct"],
            "Step4Plus_Pct": fm["Step4Plus_Pct"],
            "Step5_Pct": fm["Step5_Pct"],
            "Full_Net_USD": fm["Net_USD"],
            "Full_PF": fm["PF"],
            "Full_MaxDD_USD": fm["MaxDD_USD"],
            "Ret_to_MaxDD": fm["Ret_to_MaxDD"],
            "B1_IS_PF": mb1["PF"],
            "B2_OOS_PF": mb2["PF"],
            "Y2025_Stops": m25["Stops"],
            "Y2025_Net_USD": m25["Net_USD"],
            "Y2026_Stops": m26["Stops"],
            "Y2026_Net_USD": m26["Net_USD"],
            "Regime_Beat_Ctrl_of_15": reg_pass if fid != "C00_T01_CONTROL" else 0,
            "Freed_Bypassed": byp["Freed_Bypassed_Count"],
            "EOT_Open_B2_S1216_Kept": eot_k,
            "SB12_dStop_p2": sb12_st,
            "MonthClust_dStop_p2": mo_st,
            "NW12_Stop_p2": nw12_st,
            "SB12_dExp_p2": sb12_ex,
            "WRC70_StudStop_p": wrc_st,
            "WRC70_StudExp_p": wrc_ex,
            "MQL5_Complexity": mql5_cx,
            "Stage2_Audit_Verdict": verdict,
            "Audit_Rationale": rationale,
        })

    rank_df = pd.DataFrame(rank_rows)
    rank_df.to_csv(RES_DIR / "12_stage2_final_audit_verdict_ranking.csv", index=False)

    print("\n=== [01b] EXACT WARMUP-NaN PARITY RECONCILIATION ===")
    print(recon_df[["FilterID", "StrictRawNaN_N", "Stage1Impute_N", "Commit_f0ec3c83_N", "Stage1Impute_Net_USD", "Commit_f0ec3c83_Net_USD", "Exact_Parity_After_WarmupNaN_Reconcil"]].to_string(index=False))

    print("\n=== [12] STAGE 2 FINAL AUDIT VERDICT & RANKING TABLE ===")
    print(rank_df[["Stage2_Rank", "FilterID", "Clauses", "Full_Ret_Pct", "Full_Stops", "Full_StopRate_Pct", "Full_Net_USD", "Full_PF", "B2_OOS_PF", "Full_MaxDD_USD", "Y2025_Net_USD", "Y2026_Net_USD", "Regime_Beat_Ctrl_of_15", "WRC70_StudStop_p", "WRC70_StudExp_p", "Stage2_Audit_Verdict"]].to_string(index=False))
    print(f"\nSaved 01b, 11 ({len(rej_df)} rejected/downgraded hypotheses), and 12 ({len(rank_df)} ranked candidates) successfully.")


if __name__ == "__main__":
    main()
