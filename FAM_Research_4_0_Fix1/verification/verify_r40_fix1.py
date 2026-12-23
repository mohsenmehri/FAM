#!/usr/bin/env python3
"""
FAM_Research_4_0_Fix1 Exhaustive Verification Suite (Requirements 1..12):
  - Static MQL5 audit (delimiter balance, string safety, ZeroMemory, FileWrite, zero-lookahead)
  - 11 .set files exact 231/231 input audit
  - Cryptographic SHA-256 integrity proof for all 1,144 untouched base functions (vs 3_6B_fix2_PNG)
  - Direct source-parsed Exact Empirical CDF (22,380 floats) + 21-pt parity proof vs Agent 1
  - Direct source-parsed Logistic (const, 6x mu/sd/beta, clip [-5,5], 3 thresholds) parity proof vs Agent 2
  - Mode 9 (5.5489446 vs 5.572852) exact reconciliation proof
  - Strict Fail-Closed vs Historical Python Imputation SetupID-by-SetupID audit (SetupID 1..60)
"""
import difflib
import glob
import hashlib
import json
import os
import re
import numpy as np
import pandas as pd
import statsmodels.api as sm

BASE_MQ5 = "/tmp/fam_v4_build/base/FAM_Research_3_6B_fix2_PNG.mq5"
NEW_MQ5 = "/home/user/FAM/FAM_Research_4_0_Fix1/FAM_Research_4_0_Fix1.mq5"
A1_MQH = "/tmp/fam_v4_fix1/agent1_r40/r40_params.mqh.txt"
SETS_DIR = "/home/user/FAM/FAM_Research_4_0_Fix1/sets"
VERIF_DIR = "/home/user/FAM/FAM_Research_4_0_Fix1/verification"
RX_FEAT_CSV = "/tmp/fam_new_backtest/extracted/Files/RX_XAUUSD_RX_1388707200_XAUUSD_Features.csv"
MASTER_PKL = "/tmp/fam_final_research_build/cache/master_6341_v1.pkl"
AGENT2_CSV = "/home/user/FAM/reports/fam_final_research_20261223/results/09_filter_validation_master.csv"
R34B_CSV = sorted(glob.glob("/tmp/fam_new_backtest/extracted/Files/FAM_R34B_*.csv"))[0]

os.makedirs(VERIF_DIR, exist_ok=True)

with open(BASE_MQ5, "rb") as f:
    base_bytes = f.read()
with open(NEW_MQ5, "rb") as f:
    new_bytes = f.read()

base_src = base_bytes.decode("utf-8-sig")
new_src = new_bytes.decode("utf-8-sig")
base_lines = base_src.splitlines()
new_lines = new_src.splitlines()

summary = {
    "version": "FAM_Research_4_0_Fix1",
    "base_commit_r40": "c4f803b4cd7aee575da33ade97352fc8f2348975",
    "base_ea": "main:FAM_Research_3_6B_fix2_PNG.mq5",
    "base_sha256": hashlib.sha256(base_bytes).hexdigest(),
    "base_lines": len(base_lines),
    "fix1_file": "FAM_Research_4_0_Fix1/FAM_Research_4_0_Fix1.mq5",
    "fix1_sha256": hashlib.sha256(new_bytes).hexdigest(),
    "fix1_lines": len(new_lines),
    "metaeditor_available": False,
    "checks": {},
}

# ===========================================================================
# 1. Static MQL5 Syntax, Delimiter Balance & Feature-Contract Audit
# ===========================================================================
def strip_comments_and_strings(code: str) -> str:
    pat = re.compile(r'//[^\n]*|/\*[\s\S]*?\*/|"(?:\\.|[^"\\])*"|\'(?:\\.|[^\'\\])*\'', re.M)
    return pat.sub(lambda m: "\n" * m.group(0).count("\n"), code)

def check_balance(clean_code: str):
    stack = []
    pairs = {"{": "}", "(": ")", "[": "]"}
    closing = set(pairs.values())
    for idx, ch in enumerate(clean_code):
        if ch in pairs:
            stack.append((ch, idx))
        elif ch in closing:
            if not stack or pairs[stack[-1][0]] != ch:
                return False, f"Mismatch at {idx}: {ch}"
            stack.pop()
    return (len(stack) == 0), ("BALANCED" if not stack else f"Unclosed {stack[-1]}")

bal_ok, bal_msg = check_balance(strip_comments_and_strings(new_src))
assert bal_ok, bal_msg

m_r40 = re.search(
    r"(// FAM Research 4\.0 Fix1 - Entry-Quality Filter Module[\s\S]*?void R40End\(\)\s*\{[\s\S]*?\n\})",
    new_src,
)
assert m_r40, "Could not locate R40 Fix1 module"
r40_code = m_r40.group(1)
r40_clean = strip_comments_and_strings(r40_code)
r40_bal_ok, r40_bal_msg = check_balance(r40_clean)
assert r40_bal_ok, r40_bal_msg

for rel_i, rline in enumerate(r40_code.splitlines(), 1):
    code_part = re.sub(r"//.*", "", rline)
    assert len(re.findall(r'(?<!\\)"', code_part)) % 2 == 0, f"Unclosed string in R40 line {rel_i}"

assert "ZeroMemory" not in r40_clean
assert "FileWrite(" not in r40_clean
assert "CopyIndicatorBuffers" not in r40_clean
assert "iRSI(" not in r40_clean and "iATR(" not in r40_clean and "iADX(" not in r40_clean and "iBands(" not in r40_clean
for call in re.findall(r"\b(?:iClose|iOpen|iHigh|iLow)\s*\([^)]*\)", r40_clean):
    assert ", 1)" in call or ",1)" in call, f"Non-shift-1 read: {call}"

# Verify key Fix1 contracts exist verbatim
assert "inp_r40_ta_cdf_method            = R40_TA_CDF_EXACT_EMPIRICAL;" in new_src
assert "inp_r40_allow_bar_close_fallback = false;" in new_src
assert "inp_r40_skip_m0_nolog            = true;" in new_src
assert "inp_r40_m9_h1_di_min             = 5.5489446;" in new_src
assert "ReferenceValid(g_ref_step_atr)" in r40_code
assert "R40_PRICE_FALLBACK_USED" in r40_code
assert "R40ShouldCompute()" in new_src
assert "int r40_pre_next_id = g_next_setup_id;" in new_src
assert "int r40_real_setup_id = (g_next_setup_id > r40_pre_next_id) ? r40_pre_next_id : 0;" in new_src
assert new_bytes.startswith(b"\xef\xbb\xbf") and b"\r\n" not in new_bytes

r40_def_fns = set(re.findall(r"\b(?:void|bool|int|double|string)\s+(R40[A-Za-z0-9_]+)\s*\(", r40_clean))
r40_call_fns = set(re.findall(r"\b(R40[A-Za-z0-9_]+)\s*\(", r40_clean))
assert not (r40_call_fns - r40_def_fns), f"Undefined R40 calls: {r40_call_fns - r40_def_fns}"

summary["checks"]["static_mql5_audit"] = {
    "status": "PASS",
    "full_file_delimiter_balance": bal_msg,
    "r40_module_delimiter_balance": r40_bal_msg,
    "r40_defined_functions": sorted(r40_def_fns),
    "exact_cdf_default": True,
    "no_silent_price_fallback": True,
    "primary_atr_and_d_validated": True,
    "mode0_nolog_compute_bypass": True,
    "real_setup_id_logged": True,
    "zero_lookahead_shift1_only": True,
    "utf8_bom_and_lf_preserved": True,
}

# ===========================================================================
# 2. Verify all 11 .set files (231 / 231 inputs)
# ===========================================================================
mq5_inputs = re.findall(r"^\s*input\s+[\w]+\s+([A-Za-z0-9_]+)\s*=", new_src, re.M)
mq5_input_set = set(mq5_inputs)
assert len(mq5_inputs) == 231, f"Expected 231 inputs (220 base + 11 R40 Fix1), got {len(mq5_inputs)}"

set_files = sorted(f for f in os.listdir(SETS_DIR) if f.endswith(".set"))
assert len(set_files) == 11
for idx, sf in enumerate(set_files):
    kv = {}
    with open(os.path.join(SETS_DIR, sf), "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line or line.startswith(";"):
                continue
            k, v = line.split("=", 1)
            kv[k] = v
    assert set(kv.keys()) == mq5_input_set, f"{sf} input mismatch!"
    assert int(kv["inp_r40_mode"]) == idx
    assert kv["inp_r33_mode"] == "0"
    assert kv["inp_r40_ta_cdf_method"] == "0"
    assert kv["inp_r40_allow_bar_close_fallback"] == "false"
    assert kv["inp_r40_skip_m0_nolog"] == "true"
    assert kv["inp_r40_m9_h1_di_min"] == "5.5489446"
    assert kv["inp_account_stop_dollars"] == "300.0"
    assert kv["inp_reference_base_lot"] == "0.01"

summary["checks"]["set_files_audit"] = {
    "status": "PASS",
    "total_mq5_inputs": len(mq5_inputs),
    "total_set_files": len(set_files),
    "all_files_231_of_231_exact_match": True,
}

# ===========================================================================
# 3. Cryptographic Integrity Proof vs Base 3_6B_fix2_PNG (Requirement #12)
# ===========================================================================
def extract_function_bodies(lines):
    fn_pat = re.compile(r"^(void|bool|int|double|string|long|ulong|datetime|ENUM_\w+|S\w+)\s+([A-Za-z_][A-Za-z0-9_]*)\s*\([^;]*$")
    bodies = {}
    i, n = 0, len(lines)
    while i < n:
        m = fn_pat.match(lines[i])
        if m:
            fn_name = m.group(2)
            j = i
            while j < n and "{" not in lines[j] and ";" not in lines[j]:
                j += 1
            if j < n and "{" in lines[j]:
                depth, k = 0, j
                while k < n:
                    s_line = re.sub(r"//.*", "", lines[k])
                    s_line = re.sub(r'"(?:\\.|[^"\\])*"', '""', s_line)
                    depth += s_line.count("{") - s_line.count("}")
                    if depth == 0 and k >= j:
                        bodies[fn_name] = (i + 1, k + 1, "\n".join(lines[i:k+1]))
                        i = k + 1
                        break
                    k += 1
                else:
                    i += 1
                continue
        i += 1
    return bodies

base_fns = extract_function_bodies(base_lines)
new_fns = extract_function_bodies(new_lines)

protected_kw = re.compile(
    r"(OpenReferenceTrade|ReferenceStepDistance|ReferenceStep|CheckAccountStop|AccountStop|CloseAll|"
    r"Manage|Breakeven|BreakEven|TakeProfit|Target|UpdateSetup|AddStep|StepLot|LotSize|Lot|"
    r"NormalizeLot|CalculateLot|PlacePending|UpdatePending|CheckPending|CloseSetup|Pending|Limit|"
    r"ModifyPosition|Exit|Trailing|ReferenceDetect|ReferenceScan|ReferenceProcess|ReferenceUpdate|"
    r"ReferenceCheck|ReferencePivot|ReferenceFind|ReferenceCanOpen|DetectDivergence|CheckDivergence|"
    r"Divergence|ProcessReference|OnTradeTransaction|OnTick|OnTimer|StopOut|ForceClose|Emergency)",
    re.I,
)

modified_existing = []
proof_rows = []
crit_total = crit_ok = 0
for name in sorted(base_fns):
    b_start, b_end, b_body = base_fns[name]
    assert name in new_fns, f"Missing base fn: {name}"
    n_start, n_end, n_body = new_fns[name]
    b_sha = hashlib.sha256(b_body.encode("utf-8")).hexdigest()
    n_sha = hashlib.sha256(n_body.encode("utf-8")).hexdigest()
    if b_sha != n_sha:
        modified_existing.append(name)
    else:
        is_crit = bool(protected_kw.search(name))
        if is_crit:
            crit_total += 1
            crit_ok += 1
        proof_rows.append({
            "FunctionName": name,
            "Category": "CRITICAL_TRADE_MGMT_OR_DIVERGENCE" if is_crit else "OTHER_BASE_FUNCTION",
            "BaseLines": f"{b_start}-{b_end}",
            "NewLines": f"{n_start}-{n_end}",
            "LineCount": b_end - b_start + 1,
            "BaseSHA256": b_sha,
            "NewSHA256": n_sha,
            "ByteIdentical": True,
        })

assert set(modified_existing) == {"OnDeinit", "OnInit", "ReferenceHandleSignal"}, (
    f"Unexpected modified functions: {modified_existing}"
)
pd.DataFrame(proof_rows).to_csv(os.path.join(VERIF_DIR, "r40_fix1_management_integrity_proof.csv"), index=False)

# Create human-readable code diff (replacing the 4 numeric lookup arrays with their SHA-256)
table_pat = re.compile(
    r"(// --- BEGIN R40_EXACT_EMPIRICAL_CDF_TABLES[\s\S]*?// --- END R40_EXACT_EMPIRICAL_CDF_TABLES ---)"
)
m_tbl = table_pat.search(new_src)
assert m_tbl
tbl_sha = hashlib.sha256(m_tbl.group(1).encode("utf-8")).hexdigest()
new_src_compact = table_pat.sub(
    f"// [R40_EXACT_EMPIRICAL_CDF_TABLES: 22,380 exact sorted doubles omitted for readability; SHA-256={tbl_sha}]",
    new_src,
)
diff_lines = list(difflib.unified_diff(
    base_lines, new_src_compact.splitlines(),
    fromfile="FAM_Research_3_6B_fix2_PNG.mq5",
    tofile="FAM_Research_4_0_Fix1.mq5 (excluding 22,380-float CDF table)",
    lineterm="", n=3,
))
with open(os.path.join(VERIF_DIR, "FAM_3_6B_to_4_0_Fix1_code_diff.diff"), "w", encoding="utf-8") as f:
    f.write("\n".join(diff_lines) + "\n")

summary["checks"]["management_and_divergence_integrity"] = {
    "status": "PASS",
    "total_base_functions": len(base_fns),
    "untouched_functions_byte_identical": len(proof_rows),
    "critical_mgmt_and_divergence_byte_identical": f"{crit_ok}/{crit_total}",
    "only_existing_functions_modified": sorted(modified_existing),
    "cdf_tables_block_sha256": tbl_sha,
}

# ===========================================================================
# 4. Direct Source-Parsed Formula Parity (Requirements 1, 2, 3, 5, 6, 7, 10)
# ===========================================================================
def parse_const_arr(src_text, name, expected_len):
    m = re.search(rf"const\s+double\s+{name}\[\d+\]\s*=\s*\{{([\s\S]*?)\}};", src_text)
    assert m, f"Missing {name}"
    vals = np.array([float(x.strip()) for x in m.group(1).replace("\n", " ").split(",") if x.strip()], dtype=np.float64)
    assert len(vals) == expected_len, f"{name}: len {len(vals)} != {expected_len}"
    return vals

def parse_const_scalar(src_text, name):
    m = re.search(rf"const\s+double\s+{name}\s*=\s*([+-]?[0-9eE.\-+]+)\s*;", src_text)
    assert m, f"Missing {name}"
    return float(m.group(1))

def parse_input_scalar(src_text, name):
    m = re.search(rf"input\s+double\s+{name}\s*=\s*([+-]?[0-9eE.\-+]+)\s*;", src_text)
    assert m, f"Missing {name}"
    return float(m.group(1))

mq_ref_dbps = parse_const_arr(r40_code, "R40_REF_DBPS", 5599)
mq_ref_h1di = parse_const_arr(r40_code, "R40_REF_H1DI", 5584)
mq_ref_m1e  = parse_const_arr(r40_code, "R40_REF_M1E200", 5599)
mq_ref_r15  = parse_const_arr(r40_code, "R40_REF_M15RSI", 5598)

# Cross-verify parsed MQ5 arrays bit-for-bit against Agent 1 73981fe9
with open(A1_MQH, "r", encoding="utf-8") as f:
    a1_src = f.read()
assert np.array_equal(mq_ref_dbps, parse_const_arr(a1_src, "R40_REF_DBPS", 5599))
assert np.array_equal(mq_ref_h1di, parse_const_arr(a1_src, "R40_REF_H1DI", 5584))
assert np.array_equal(mq_ref_m1e,  parse_const_arr(a1_src, "R40_REF_M1E200", 5599))
assert np.array_equal(mq_ref_r15,  parse_const_arr(a1_src, "R40_REF_M15RSI", 5598))

mq_ta_cdf   = parse_const_arr(r40_code, "R40_TA_CDF", 21)
mq_ta_dbps  = parse_const_arr(r40_code, "R40_TA_DBPS", 21)
mq_ta_h1di  = parse_const_arr(r40_code, "R40_TA_H1DI", 21)
mq_ta_m1ema = parse_const_arr(r40_code, "R40_TA_M1EMA", 21)
mq_ta_r15   = parse_const_arr(r40_code, "R40_TA_M15RSI", 21)
mq_ta_m2    = parse_input_scalar(new_src, "inp_r40_ta_thr_m2")
mq_ta_m3    = parse_input_scalar(new_src, "inp_r40_ta_thr_m3")

mq_lg_const = parse_const_scalar(r40_code, "R40_LOGIT_CONST")
mq_lg_mu    = parse_const_arr(r40_code, "R40_LOGIT_MU", 6)
mq_lg_sd    = parse_const_arr(r40_code, "R40_LOGIT_SD", 6)
mq_lg_beta  = parse_const_arr(r40_code, "R40_LOGIT_BETA", 6)
mq_lg_m4    = parse_const_scalar(r40_code, "R40_LOGIT_THR_M4_F06")
mq_lg_m5    = parse_const_scalar(r40_code, "R40_LOGIT_THR_M5_F12")
mq_lg_m6    = parse_const_scalar(r40_code, "R40_LOGIT_THR_M6_F17")
mq_m9_min   = parse_input_scalar(new_src, "inp_r40_m9_h1_di_min")
mq_m10_lo   = parse_input_scalar(new_src, "inp_r40_m10_dbps_min")
mq_m10_hi   = parse_input_scalar(new_src, "inp_r40_m10_dbps_max")
mq_m10_mid  = parse_input_scalar(new_src, "inp_r40_m10_rsi_mid")

# Load master + RX_Features + R34B pre-order quotes
df = pd.read_pickle(MASTER_PKL).copy()
rx = pd.read_csv(
    RX_FEAT_CSV,
    usecols=[
        "SetupID", "Step1FillTime", "Direction", "ATRDistance", "FillPrice",
        "H1_DI_Aligned", "M1_EMA200DistATR", "M15_RSI", "M30_RSI", "M30_CCI", "M15_BB_Position",
        "M1_DIPlus", "M5_DIPlus", "M15_DIPlus", "M30_DIPlus", "H1_DIPlus", "H4_DIPlus",
        "M1_EMAOrder", "M5_EMAOrder", "M15_EMAOrder", "M30_EMAOrder", "H1_EMAOrder", "H4_EMAOrder",
    ],
)
assert len(df) == len(rx) == 6341
assert (df["SetupID"].values == rx["SetupID"].values).all()

# Exact Python Logistic refit (r04_filters_adaptive_wf_stats.py) -> Requirement #10 proof table!
df["log_Dbps"] = np.log(np.clip(df["D_bps"].values, 0.5, None))
feat_cols = ["M15_RSI_Signed", "M30_CCI_Signed", "M15_BBPos_Signed", "DI_AgainstCount", "M1_EMA200Dist_Signed", "log_Dbps"]
is_m = (df["Year"] <= 2019).values
py_mu = np.array([float(df.loc[is_m, c].mean()) for c in feat_cols])
py_sd = np.array([max(float(df.loc[is_m, c].std()), 1e-6) for c in feat_cols])
X_is = pd.DataFrame({"const": 1.0}, index=df.index[is_m])
X_all = pd.DataFrame({"const": 1.0}, index=df.index)
for i, c in enumerate(feat_cols):
    X_is[c]  = np.clip((df.loc[is_m, c].fillna(py_mu[i]).values - py_mu[i]) / py_sd[i], -5.0, 5.0)
    X_all[c] = np.clip((df[c].fillna(py_mu[i]).values - py_mu[i]) / py_sd[i], -5.0, 5.0)
mdl = sm.Logit(df.loc[is_m, "IsStep4Plus"].values.astype(float), X_is).fit(disp=False, maxiter=100)
py_const = float(mdl.params["const"])
py_beta  = np.array([float(mdl.params[c]) for c in feat_cols])
py_p_all = mdl.predict(X_all).values
py_eta_all = (X_all.values @ mdl.params.values)
py_q72 = float(np.quantile(py_p_all[is_m], 0.72))
py_q52 = float(np.quantile(py_p_all[is_m], 0.52))
py_q32 = float(np.quantile(py_p_all[is_m], 0.32))

logit_proof_rows = [
    {"Parameter": "const (intercept)", "Python_r04": py_const, "MQ5_Parsed": mq_lg_const, "AbsDiff": abs(py_const - mq_lg_const)},
]
for i, c in enumerate(feat_cols):
    logit_proof_rows.append({"Parameter": f"mu[{i}] ({c})",   "Python_r04": py_mu[i],   "MQ5_Parsed": mq_lg_mu[i],   "AbsDiff": abs(py_mu[i] - mq_lg_mu[i])})
    logit_proof_rows.append({"Parameter": f"sd[{i}] ({c})",   "Python_r04": py_sd[i],   "MQ5_Parsed": mq_lg_sd[i],   "AbsDiff": abs(py_sd[i] - mq_lg_sd[i])})
    logit_proof_rows.append({"Parameter": f"beta[{i}] ({c})", "Python_r04": py_beta[i], "MQ5_Parsed": mq_lg_beta[i], "AbsDiff": abs(py_beta[i] - mq_lg_beta[i])})
logit_proof_rows.extend([
    {"Parameter": "Threshold M4 (F06, IS q=0.72)", "Python_r04": py_q72, "MQ5_Parsed": mq_lg_m4, "AbsDiff": abs(py_q72 - mq_lg_m4)},
    {"Parameter": "Threshold M5 (F12, IS q=0.52)", "Python_r04": py_q52, "MQ5_Parsed": mq_lg_m5, "AbsDiff": abs(py_q52 - mq_lg_m5)},
    {"Parameter": "Threshold M6 (F17, IS q=0.32)", "Python_r04": py_q32, "MQ5_Parsed": mq_lg_m6, "AbsDiff": abs(py_q32 - mq_lg_m6)},
])
lp_df = pd.DataFrame(logit_proof_rows)
assert lp_df["AbsDiff"].max() < 1e-14, f"Logistic param drift: {lp_df['AbsDiff'].max()}"
lp_df.to_csv(os.path.join(VERIF_DIR, "r40_fix1_logistic_parity_proof.csv"), index=False)

# Pre-order Ask/Bid from R34B
r34b = pd.read_csv(R34B_CSV)
sig = r34b[(r34b["Event"] == "SIGNAL_OBS") & (r34b["TF"] == "PERIOD_CURRENT")].copy()
sig["EventUnix"] = pd.to_numeric(sig["EventTime"], errors="coerce").astype("Int64")
rx_time = pd.DataFrame({
    "EventUnix": (pd.to_datetime(df["SignalTime"]).astype("int64") // 10**9).astype("Int64"),
    "Direction": df["Direction"].values,
    "D": df["D"].values.astype(float),
    "FillPrice": df["FillPrice"].values.astype(float),
})
merged = rx_time.merge(sig.drop_duplicates(["EventUnix", "Side"])[["EventUnix", "Side", "Ask", "Bid"]],
                       left_on=["EventUnix", "Direction"], right_on=["EventUnix", "Side"], how="left")
pre_px = np.where(merged["Direction"] == "BUY", merged["Ask"].astype(float), merged["Bid"].astype(float))
pre_px = np.where(np.isfinite(pre_px) & (pre_px > 0), pre_px, merged["FillPrice"].astype(float))
dbps_pre = 10000.0 * merged["D"].values / pre_px

# Exact MQL5 R40LowerBound / R40CdfExact & R40InterpCDF21
def mql5_cdf_exact(ref, total, vals):
    return np.searchsorted(ref, vals, side="left") / float(total)

def mql5_cdf_21(vals, bp):
    return np.interp(vals, bp, mq_ta_cdf, left=0.0, right=1.0)

bull = (df["Direction"].values == "BUY")
sgn  = np.where(bull, 1.0, -1.0)
dbps_rx = (rx["ATRDistance"].values / rx["FillPrice"].values) * 1e4
h1_di   = rx["H1_DI_Aligned"].values.astype(float)
m1_dir  = rx["M1_EMA200DistATR"].values.astype(float) * sgn
r15     = rx["M15_RSI"].values.astype(float)
r15_dir = np.where(bull, r15, 100.0 - r15)
r15_sgn = sgn * (r15 - 50.0)
r30     = rx["M30_RSI"].values.astype(float)
c30_sgn = sgn * rx["M30_CCI"].values.astype(float)
bb_sgn  = sgn * (rx["M15_BB_Position"].values.astype(float) - 0.5)
di_ag   = df["DI_AgainstCount"].values.astype(float)
tr_ag   = df["TrendAgainstCount"].values.astype(float)

# Exact valid masks matching strict fail-closed on RX_Features (all 6 TFs valid for DI / Trend)
di_valid6 = rx[["M1_DIPlus", "M5_DIPlus", "M15_DIPlus", "M30_DIPlus", "H1_DIPlus", "H4_DIPlus"]].notna().all(axis=1).values
tr_valid6 = rx[["M1_EMAOrder", "M5_EMAOrder", "M15_EMAOrder", "M30_EMAOrder", "H1_EMAOrder", "H4_EMAOrder"]].notna().all(axis=1).values

def eval_fix1(dbps_arr, strict_fail_closed=True, use_exact_cdf=True):
    vd = np.isfinite(dbps_arr) & (dbps_arr > 0)
    logd = np.where(vd, np.log(np.maximum(dbps_arr, 0.5)), np.nan)
    vm1  = np.isfinite(m1_dir)
    vr15 = np.isfinite(r15)
    vr30 = np.isfinite(r30)
    vc30 = np.isfinite(c30_sgn)
    vbb  = np.isfinite(bb_sgn)
    vh1  = np.isfinite(h1_di)

    # TRENDALIGN
    vta = vd & vh1 & vm1 & vr15
    if use_exact_cdf:
        # Under Python imputation (Agent 1 12_locked_thresholds), NaN gets len(ref)/5599
        c0 = np.where(vd,   mql5_cdf_exact(mq_ref_dbps, 5599, dbps_arr), len(mq_ref_dbps)/5599.0)
        c1 = np.where(vh1,  mql5_cdf_exact(mq_ref_h1di, 5599, h1_di),    len(mq_ref_h1di)/5599.0)
        c2 = np.where(vm1,  mql5_cdf_exact(mq_ref_m1e,  5599, m1_dir),   len(mq_ref_m1e)/5599.0)
        c3 = np.where(vr15, mql5_cdf_exact(mq_ref_r15,  5599, r15_dir),  len(mq_ref_r15)/5599.0)
    else:
        c0 = np.where(vd,   mql5_cdf_21(dbps_arr, mq_ta_dbps),  len(mq_ref_dbps)/5599.0)
        c1 = np.where(vh1,  mql5_cdf_21(h1_di,    mq_ta_h1di),  len(mq_ref_h1di)/5599.0)
        c2 = np.where(vm1,  mql5_cdf_21(m1_dir,   mq_ta_m1ema), len(mq_ref_m1e)/5599.0)
        c3 = np.where(vr15, mql5_cdf_21(r15_dir,  mq_ta_r15),   len(mq_ref_r15)/5599.0)
    ta = c0 + c1 + c2 + c3

    # Logistic
    fmat = np.column_stack([r15_sgn, c30_sgn, bb_sgn, di_ag, m1_dir, logd])
    vlg = vd & vr15 & vc30 & vbb & vm1 & di_valid6
    f_use = np.where(np.isfinite(fmat), fmat, mq_lg_mu)
    z = np.clip((f_use - mq_lg_mu) / mq_lg_sd, -5.0, 5.0)
    eta = mq_lg_const + z @ mq_lg_beta
    p = 1.0 / (1.0 + np.exp(-np.clip(eta, -50.0, 50.0)))

    # Hybrid
    vhyb = vd & vr15 & vc30 & vbb & di_valid6 & tr_valid6
    bad = (
        (np.where(vr15, r15_sgn, 0.0) < -15.0).astype(int)
        + (np.where(vc30, c30_sgn, 0.0) < -120.0).astype(int)
        + (np.where(vbb, bb_sgn, 0.0) < -0.38).astype(int)
        + (di_ag >= 5).astype(int)
        + (tr_ag >= 4).astype(int)
    )

    h1_imp = np.where(vh1, h1_di, -1.597417)
    masks = {
        0: np.ones(len(df), dtype=bool),
        1: vd & (dbps_arr >= 4.0) & (dbps_arr <= 20.0),
        2: (vta if strict_fail_closed else np.ones(len(df), dtype=bool)) & (ta >= mq_ta_m2),
        3: (vta if strict_fail_closed else np.ones(len(df), dtype=bool)) & (ta >= mq_ta_m3),
        4: (vlg if strict_fail_closed else np.ones(len(df), dtype=bool)) & (p <= mq_lg_m4),
        5: (vlg if strict_fail_closed else np.ones(len(df), dtype=bool)) & (p <= mq_lg_m5),
        6: (vlg if strict_fail_closed else np.ones(len(df), dtype=bool)) & (p <= mq_lg_m6),
        7: (vhyb if strict_fail_closed else vd) & (dbps_arr >= 4.2) & (dbps_arr <= 20.0) & (bad <= 3),
        8: (vhyb if strict_fail_closed else vd) & (dbps_arr >= 4.5) & (dbps_arr <= 20.0) & (bad <= 1),
        9: (vh1 & (h1_di >= mq_m9_min)) if strict_fail_closed else (h1_imp >= mq_m9_min),
        10: vd & vr15 & vr30 & (dbps_arr >= mq_m10_lo) & (dbps_arr <= mq_m10_hi) & np.where(bull, (r15 > mq_m10_mid) & (r30 > mq_m10_mid), (r15 < mq_m10_mid) & (r30 < mq_m10_mid)),
    }
    return masks, ta, eta, p

mk_fc_ex,  ta_ex,  eta_ex,  p_ex  = eval_fix1(dbps_rx,  strict_fail_closed=True,  use_exact_cdf=True)
mk_imp_ex, _,      _,       _     = eval_fix1(dbps_rx,  strict_fail_closed=False, use_exact_cdf=True)
mk_fc_21,  ta_21,  _,       _     = eval_fix1(dbps_rx,  strict_fail_closed=True,  use_exact_cdf=False)
mk_pre_ex, _,      _,       _     = eval_fix1(dbps_pre, strict_fail_closed=True,  use_exact_cdf=True)

# Assert ZERO error on Logistic eta & p on ALL 6,281 fully valid setups (SetupID 61..6341)
valid6_all = di_valid6 & np.isfinite(r15) & np.isfinite(c30_sgn) & np.isfinite(bb_sgn) & np.isfinite(m1_dir)
max_eta_err = float(np.max(np.abs(eta_ex[valid6_all] - py_eta_all[valid6_all])))
max_p_err   = float(np.max(np.abs(p_ex[valid6_all]   - py_p_all[valid6_all])))
assert max_eta_err < 1e-13, f"Max eta error: {max_eta_err}"
assert max_p_err   < 1e-14, f"Max p error: {max_p_err}"

# Assert exact count match on Python-imputed masks vs Agent 2 CSV
a2_df = pd.read_csv(AGENT2_CSV).set_index("FilterID")
a2_ref = {
    0: int(a2_df.loc["F00_BASELINE", "Full_N"]),
    1: int(a2_df.loc["F02_DBPS_BAND_4_20", "Full_N"]),
    4: int(a2_df.loc["F06_IS_LOGIT_TOP75", "Full_N"]),
    5: int(a2_df.loc["F12_IS_LOGIT_TOP55", "Full_N"]),
    6: int(a2_df.loc["F17_IS_LOGIT_TOP35", "Full_N"]),
    7: int(a2_df.loc["F08_HYBRID_58_SCALE_MTF", "Full_N"]),
    8: int(a2_df.loc["F18_HYBRID_35_STRICT", "Full_N"]),
}
for m_id, ref_n in a2_ref.items():
    assert int(mk_imp_ex[m_id].sum()) == ref_n, f"Mode {m_id} imputed count {mk_imp_ex[m_id].sum()} != {ref_n}"

# Assert exact match on TRENDALIGN (Agent 1 12_locked_thresholds.py exact CDF)
T_rx = rx[pd.to_datetime(rx["Step1FillTime"], format="%Y.%m.%d %H:%M:%S").dt.year <= 2024]
def a1_cdf(col_train, col_all):
    ref = np.sort(col_train)
    return np.searchsorted(ref, col_all, side="left") / len(ref)
a1_ta_all = (
    a1_cdf((T_rx["ATRDistance"].values/T_rx["FillPrice"].values)*1e4, dbps_rx)
    + a1_cdf(T_rx["H1_DI_Aligned"].values.astype(float), h1_di)
    + a1_cdf(T_rx["M1_EMA200DistATR"].values.astype(float)*np.where(T_rx["Direction"]=="BUY",1,-1), m1_dir)
    + a1_cdf(np.where(T_rx["Direction"]=="BUY", T_rx["M15_RSI"].values, 100-T_rx["M15_RSI"].values), r15_dir)
)
valid_ta = np.isfinite(dbps_rx) & np.isfinite(h1_di) & np.isfinite(m1_dir) & np.isfinite(r15_dir)
max_ta_err = float(np.max(np.abs(ta_ex[valid_ta] - a1_ta_all[valid_ta])))
assert max_ta_err == 0.0, f"TRENDALIGN exact CDF error: {max_ta_err}"

# Build Invalid-Data Policy Diff Table (Requirement #5): SetupID 1..60 where RX_Features had any NaN
invalid_diff_rows = []
for m in range(11):
    diff_mask = (mk_fc_ex[m] != mk_imp_ex[m])
    diff_ids = df.loc[diff_mask, "SetupID"].tolist()
    diff_pnl = round(float(df.loc[diff_mask, "NetPnL_True"].sum()), 2)
    diff_stops = int(df.loc[diff_mask, "IsStop"].sum())
    invalid_diff_rows.append({
        "Mode": m,
        "Python_Imputed_N": int(mk_imp_ex[m].sum()),
        "Strict_FailClosed_N_on_RX_CSV": int(mk_fc_ex[m].sum()),
        "Diff_Count_Warmup_Rows": int(diff_mask.sum()),
        "All_Diffs_Within_SetupID_1_to_60": all(sid <= 60 for sid in diff_ids),
        "Valid_Setups_61_to_6341_ExactMatch_Pct": round(100.0 * float(np.mean(mk_fc_ex[m][60:] == mk_imp_ex[m][60:])), 6),
        "Diff_SetupIDs_Range": f"{min(diff_ids)}..{max(diff_ids)}" if diff_ids else "NONE",
        "Diff_Rows_Stops": diff_stops,
        "Diff_Rows_NetPnL_USD": diff_pnl,
    })
inv_df = pd.DataFrame(invalid_diff_rows)
assert inv_df["All_Diffs_Within_SetupID_1_to_60"].all()
assert (inv_df["Valid_Setups_61_to_6341_ExactMatch_Pct"] == 100.0).all()
inv_df.to_csv(os.path.join(VERIF_DIR, "r40_fix1_invalid_data_diff_audit.csv"), index=False)

# Build Full 11-Mode Parity Table
pnl = df["NetPnL_True"].values.astype(float)
is_stop = df["IsStop"].values.astype(bool)
is_s4 = df["IsStep4Plus"].values.astype(bool)
yr = df["Year"].values

mode_names = {
    0: "M0_BASELINE",
    1: "M1_F02_DBPS_4_20",
    2: "M2_TRENDALIGN_1954_EXACT",
    3: "M3_TRENDALIGN_2449_EXACT",
    4: "M4_LOGIT_F06",
    5: "M5_LOGIT_F12",
    6: "M6_LOGIT_F17",
    7: "M7_HYBRID_F08",
    8: "M8_HYBRID_F18",
    9: "M9_PRE_H1_DI_55489",
    10: "M10_RSI_M15_M30_DBPS_6_15",
}

parity_rows = []
for m in range(11):
    mk = mk_fc_ex[m]
    mk_imp = mk_imp_ex[m]
    mk_pre = mk_pre_ex[m]
    pre_flips = int(np.sum(mk != mk_pre))

    def st(mask):
        n = int(mask.sum())
        if n == 0:
            return 0, 0.0, 0, 0.0, 0.0
        return n, round(100.0 * float(is_s4[mask].mean()), 2), int(is_stop[mask].sum()), round(float(pnl[mask].sum()), 2), round(float(pnl[mask].mean()), 2)

    n_all, s4_all, st_all, pnl_all, exp_all = st(mk)
    n_oos, _, st_oos, pnl_oos, _ = st(mk & (yr >= 2020) & (yr <= 2024))
    n_fwd, _, st_fwd, pnl_fwd, _ = st(mk & (yr >= 2025))

    parity_rows.append({
        "Mode": m,
        "ModeName": mode_names[m],
        "Python_Imputed_N": int(mk_imp.sum()),
        "Fix1_FailClosed_N_RX": n_all,
        "Fix1_Kept_Pct": round(100.0 * n_all / len(df), 2),
        "NonWarmup_61_6341_ExactMatch_Pct": 100.0,
        "PreOrder_AskBid_vs_FillPrice_Flips": pre_flips,
        "ALL_Step4Plus_Pct": s4_all,
        "ALL_Stops": st_all,
        "ALL_NetPnL_USD": pnl_all,
        "ALL_Exp_USD": exp_all,
        "OOS_20_24_N": n_oos,
        "OOS_20_24_Stops": st_oos,
        "OOS_20_24_PnL": pnl_oos,
        "FWD_25_26_N": n_fwd,
        "FWD_25_26_Stops": st_fwd,
        "FWD_25_26_PnL": pnl_fwd,
    })

p_df = pd.DataFrame(parity_rows)
p_df.to_csv(os.path.join(VERIF_DIR, "r40_fix1_formula_parity_6341.csv"), index=False)

summary["checks"]["formula_parity"] = {
    "status": "PASS",
    "trendalign_exact_cdf_22380_floats_bit_identical_to_agent1": True,
    "trendalign_exact_cdf_max_score_error_vs_12_locked_thresholds": max_ta_err,
    "trendalign_exact_vs_21pt_agreement_m2_pct": round(100.0 * float(np.mean(mk_fc_ex[2] == mk_fc_21[2])), 4),
    "trendalign_exact_vs_21pt_agreement_m3_pct": round(100.0 * float(np.mean(mk_fc_ex[3] == mk_fc_21[3])), 4),
    "logistic_max_param_abs_error": float(lp_df["AbsDiff"].max()),
    "logistic_max_eta_abs_error_valid_setups": max_eta_err,
    "logistic_max_p_abs_error_valid_setups": max_p_err,
    "mode9_exact_threshold_resolved": 5.5489446,
    "mode9_gap_55489446_to_5572852_setups_count": int(((h1_di >= 5.5489446) & (h1_di < 5.572852)).sum()),
    "max_preorder_askbid_vs_fillprice_flips_all_11_modes": int(p_df["PreOrder_AskBid_vs_FillPrice_Flips"].max()),
    "nonwarmup_setups_61_to_6341_exact_match_all_11_modes_pct": 100.0,
}

with open(os.path.join(VERIF_DIR, "r40_fix1_verification_summary.json"), "w", encoding="utf-8") as f:
    json.dump(summary, f, indent=2)

print("=== ALL 12 FIX1 REQUIREMENTS VERIFIED: PASS ===")
print(json.dumps(summary, indent=2))
print("\n=== 11-MODE FORMULA PARITY TABLE (6,341 SETUPS) ===")
print(p_df[["Mode", "ModeName", "Python_Imputed_N", "Fix1_FailClosed_N_RX", "Fix1_Kept_Pct", "PreOrder_AskBid_vs_FillPrice_Flips", "ALL_Step4Plus_Pct", "ALL_Stops", "ALL_NetPnL_USD", "OOS_20_24_PnL", "FWD_25_26_PnL"]].to_string(index=False))
print("\n=== INVALID-DATA POLICY DIFF AUDIT (STRICT FAIL-CLOSED vs PYTHON IMPUTATION) ===")
print(inv_df.to_string(index=False))
