#!/usr/bin/env python3
"""
FAM Phase 5.4 — Unified Transparent Test Runner (Validator v4)
--------------------------------------------------------------
Runs Suite A (Portable Unit + V3-Carried + V4 Positive/Fault-Injection Tests)
and Suite B (Real Phase 5.1 Archive Compatibility Tests), reporting
PASS / FAIL / ERROR / SKIP explicitly and separately (zero hidden skips),
plus a dedicated SkipProof verification when the real archive path is absent.
"""

from __future__ import annotations

import json
import os
import pathlib
import subprocess
import sys
import unittest

THIS_DIR = pathlib.Path(__file__).resolve().parent


def _run_suite_module(module_name: str, label: str) -> dict:
    loader = unittest.TestLoader()
    suite = loader.loadTestsFromName(module_name)
    runner = unittest.TextTestRunner(verbosity=2, stream=sys.stdout)
    print(f"\n==================== {label} ({module_name}) ====================")
    res = runner.run(suite)
    total = res.testsRun
    failed = len(res.failures)
    errors = len(res.errors)
    skipped = len(res.skipped)
    passed = total - failed - errors - skipped
    return {
        "suite": label,
        "module": module_name,
        "TOTAL": total,
        "PASS": passed,
        "FAIL": failed,
        "ERROR": errors,
        "SKIP": skipped,
        "skipped_details": [(str(t), reason) for t, reason in res.skipped],
        "ok": res.wasSuccessful(),
    }


def _run_skip_proof_subprocess() -> dict:
    """Prove Suite B explicitly emits SKIP=3 (never false PASS!) when archive is absent."""
    env = dict(os.environ, FAM_PHASE51_RAW_DIR="/tmp/__nonexistent_fam_p51_skip_proof_v4__")
    code = (
        "import json, sys, unittest; "
        f"sys.path.insert(0, {str(THIS_DIR)!r}); "
        "suite = unittest.TestLoader().loadTestsFromName('test_real_phase51_compat_v4'); "
        "res = unittest.TextTestRunner(verbosity=0).run(suite); "
        "tot = res.testsRun; f = len(res.failures); e = len(res.errors); s = len(res.skipped); "
        "print(json.dumps({'TOTAL': tot, 'PASS': tot-f-e-s, 'FAIL': f, 'ERROR': e, 'SKIP': s, 'ok': res.wasSuccessful()}))"
    )
    cp = subprocess.run([sys.executable, "-B", "-c", code], env=env, capture_output=True, text=True, check=True)
    return json.loads(cp.stdout.strip().splitlines()[-1])


def main() -> int:
    sys.path.insert(0, str(THIS_DIR))
    s_unit = _run_suite_module("test_unit_fixtures_v4", "Suite A — Portable Unit + V3-Carried + V4 Audit Tests")
    s_real = _run_suite_module("test_real_phase51_compat_v4", "Suite B — Real Phase 5.1 Archive Compatibility")
    skip_proof = _run_skip_proof_subprocess()

    summary = {
        "validator_version": "v4",
        "suites": [s_unit, s_real],
        "totals": {
            "TOTAL": s_unit["TOTAL"] + s_real["TOTAL"],
            "PASS": s_unit["PASS"] + s_real["PASS"],
            "FAIL": s_unit["FAIL"] + s_real["FAIL"],
            "ERROR": s_unit["ERROR"] + s_real["ERROR"],
            "SKIP": s_unit["SKIP"] + s_real["SKIP"],
        },
        "suite_b_absent_archive_skip_proof": skip_proof,
        "all_ok": bool(s_unit["ok"] and s_real["ok"] and skip_proof["SKIP"] == 3 and skip_proof["PASS"] == 0 and skip_proof["ok"]),
    }

    out_path = THIS_DIR / "test_execution_summary_v4.json"
    out_path.write_text(json.dumps(summary, indent=2), encoding="utf-8")

    print("\n==================== SUMMARY (VALIDATOR V4) ====================")
    for s in summary["suites"]:
        print(f"  {s['suite']}: TOTAL={s['TOTAL']} | PASS={s['PASS']} | FAIL={s['FAIL']} | ERROR={s['ERROR']} | SKIP={s['SKIP']}")
    t = summary["totals"]
    print(f"  COMBINED TOTALS: TOTAL={t['TOTAL']} | PASS={t['PASS']} | FAIL={t['FAIL']} | ERROR={t['ERROR']} | SKIP={t['SKIP']}")
    print(f"  Suite B Absent-Archive SkipProof: TOTAL={skip_proof['TOTAL']} | PASS={skip_proof['PASS']} | FAIL={skip_proof['FAIL']} | ERROR={skip_proof['ERROR']} | SKIP={skip_proof['SKIP']}")
    print(f"  Saved summary JSON -> {out_path}")
    return 0 if summary["all_ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
