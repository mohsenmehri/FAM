#!/usr/bin/env python3
"""
FAM Phase 5.4 — Structured Test Runner for Validator v3 (Separate PASS / FAIL / ERROR / SKIP Reporting)
-------------------------------------------------------------------------------------------------------
Runs:
  1) Suite A: `test_unit_fixtures_v3.py` (Portable Unit + Fail-Closed Fault Injection)
  2) Suite B: `test_real_phase51_compat_v3.py` (Real Phase 5.1 Archive Compatibility; SKIP if absent)
  3) Suite B-SkipProof: `test_real_phase51_compat_v3.py` with `FAM_REAL_PHASE51_DIR=/nonexistent_p51`
     to explicitly prove missing archives report `SKIP=3, PASS=0, FAIL=0` (NEVER false PASS).

Writes structured counts to `test_execution_summary_v3.json`.
"""

from __future__ import annotations

import json
import os
import pathlib
import subprocess
import sys
import unittest
from datetime import datetime, timezone

THIS_DIR = pathlib.Path(__file__).resolve().parent


def run_suite_in_subprocess(module_file: str, extra_env: dict[str, str] | None = None) -> dict:
    code = (
        "import json, sys, unittest; "
        f"sys.path.insert(0, {str(THIS_DIR)!r}); "
        f"suite = unittest.defaultTestLoader.loadTestsFromName({module_file[:-3]!r}); "
        "res = unittest.TextTestRunner(stream=sys.stderr, verbosity=2).run(suite); "
        "n_run = res.testsRun; "
        "n_fail = len(res.failures); "
        "n_err = len(res.errors); "
        "n_skip = len(res.skipped); "
        "n_pass = n_run - n_fail - n_err - n_skip; "
        "print(json.dumps({'tests_run': n_run, 'PASS': n_pass, 'FAIL': n_fail, 'ERROR': n_err, 'SKIP': n_skip, 'skipped_details': [(str(t), r) for t, r in res.skipped]}))"
    )
    env = dict(os.environ)
    if extra_env:
        env.update(extra_env)
    cp = subprocess.run([sys.executable, "-B", "-c", code], env=env, capture_output=True, text=True)
    if not cp.stdout.strip():
        raise RuntimeError(f"Runner failed for {module_file}: stderr={cp.stderr}")
    summary = json.loads(cp.stdout.strip().splitlines()[-1])
    summary["suite_file"] = module_file
    summary["stderr_log"] = cp.stderr
    return summary


def main() -> None:
    print("=== FAM Phase 5.4 Validator v3 Test Execution ===")
    s_unit = run_suite_in_subprocess("test_unit_fixtures_v3.py")
    print(f"[Suite A — Portable Unit & Fail-Closed] PASS={s_unit['PASS']} FAIL={s_unit['FAIL']} ERROR={s_unit['ERROR']} SKIP={s_unit['SKIP']}")

    s_real = run_suite_in_subprocess("test_real_phase51_compat_v3.py")
    print(f"[Suite B — Real Phase 5.1 Compat]       PASS={s_real['PASS']} FAIL={s_real['FAIL']} ERROR={s_real['ERROR']} SKIP={s_real['SKIP']}")

    s_skip_proof = run_suite_in_subprocess(
        "test_real_phase51_compat_v3.py",
        extra_env={"FAM_REAL_PHASE51_DIR": "/nonexistent_phase51_archive_path_for_skip_test"},
    )
    print(f"[Suite B-SkipProof — Missing Archive]   PASS={s_skip_proof['PASS']} FAIL={s_skip_proof['FAIL']} ERROR={s_skip_proof['ERROR']} SKIP={s_skip_proof['SKIP']}")

    assert s_unit["FAIL"] == 0 and s_unit["ERROR"] == 0 and s_unit["SKIP"] == 0
    assert s_real["FAIL"] == 0 and s_real["ERROR"] == 0
    assert s_skip_proof["PASS"] == 0 and s_skip_proof["FAIL"] == 0 and s_skip_proof["ERROR"] == 0 and s_skip_proof["SKIP"] == 3, (
        f"Skip-proof failed! Expected PASS=0, SKIP=3 when archive missing, got: {s_skip_proof}"
    )

    combined = {
        "generated_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "totals_default_env": {
            "PASS": s_unit["PASS"] + s_real["PASS"],
            "FAIL": s_unit["FAIL"] + s_real["FAIL"],
            "ERROR": s_unit["ERROR"] + s_real["ERROR"],
            "SKIP": s_unit["SKIP"] + s_real["SKIP"],
        },
        "suites": {
            "suite_A_portable_unit_and_fail_closed": {k: v for k, v in s_unit.items() if k != "stderr_log"},
            "suite_B_real_phase51_compatibility": {k: v for k, v in s_real.items() if k != "stderr_log"},
            "suite_B_skip_proof_when_archive_absent": {k: v for k, v in s_skip_proof.items() if k != "stderr_log"},
        },
    }
    out_p = THIS_DIR / "test_execution_summary_v3.json"
    out_p.write_text(json.dumps(combined, indent=2), encoding="utf-8")
    print(f"\n[ALL VERIFIED] Totals (default env): PASS={combined['totals_default_env']['PASS']}, FAIL={combined['totals_default_env']['FAIL']}, ERROR={combined['totals_default_env']['ERROR']}, SKIP={combined['totals_default_env']['SKIP']}")
    print(f"[SKIP-PROOF VERIFIED] When real archive absent -> PASS=0, FAIL=0, SKIP=3 (NEVER false PASS!)")
    print(f"Summary saved: {out_p.name}")


if __name__ == "__main__":
    main()
