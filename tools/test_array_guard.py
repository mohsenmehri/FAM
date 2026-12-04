#!/usr/bin/env python3
"""
test_array_guard.py — regression test for the runtime crash

    Error on bar N: 'In array.get()' function. Index 0 is out of bounds,
    array size is 0.

In Pine v5 the natural-looking loop

    for i = 0 to array.size(a) - 1
        array.get(a, i)

is NOT a no-op when `a` is empty: the loop body still runs once with i = 0,
and the array access throws. The same trap exists in the `while` form when the
first read happens before the check. Anything reading an array whose size can
be 0 must be fenced by `if array.size(a) > 0`.

This script models the three shapes and asserts that only the fenced one is
safe, then verifies the *.pine files in the repo use the fenced shape.

Run: python3 tools/test_array_guard.py
"""

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
FAILS = []


class PineRuntimeError(Exception):
    pass


def pine_for_loop_unguarded(arr, body):
    """Emulate `for i = 0 to array.size(arr) - 1` — one iteration even if empty."""
    hi = len(arr) - 1
    i = 0
    while True:
        body(i)                      # bottom-tested range: runs at least once
        if i >= hi:
            break
        i += 1


def pine_for_loop_guarded(arr, body):
    """Emulate `if array.size(arr) > 0` + `for i = 0 to array.size(arr) - 1`."""
    if len(arr) > 0:
        for i in range(len(arr)):
            body(i)


def check(name, cond, detail=""):
    if cond:
        print(f"  PASS  {name}")
    else:
        FAILS.append(name)
        print(f"  FAIL  {name}   {detail}")


def main():
    print("1) the dangerous shape really does crash on an empty array")
    crashed = False
    try:
        pine_for_loop_unguarded([], lambda i: (_ for _ in ()).throw(
            PineRuntimeError("Index 0 is out of bounds, array size is 0"))
            if i >= 0 else None)
    except PineRuntimeError as e:
        crashed = str(e)
    check("unguarded loop over [] raises", bool(crashed), crashed)

    print("2) the fenced shape is a no-op on an empty array")
    calls = []
    pine_for_loop_guarded([], calls.append)
    check("guarded loop over [] does nothing", calls == [], calls)

    print("3) and still works on a filled array")
    seen = []
    pine_for_loop_guarded([10, 20, 30], seen.append)
    check("guarded loop visits every element", seen == [0, 1, 2], seen)

    print("4) the repo: no unguarded empty-able loop remains")
    bad = []
    for f in sorted((ROOT / "strategy").glob("*.pine")):
        if f.name.startswith("MT5_VARSI_v3.5"):
            continue                       # frozen original, not edited
        lines = f.read_text(encoding="utf-8").split("\n")
        for n, ln in enumerate(lines, 1):
            m = re.search(r"for\s+\w+\s*=\s*0\s+to\s+array\.size\((\w+)\)\s*-\s*1", ln)
            if not m:
                continue
            arr = m.group(1)
            ind = len(ln) - len(ln.lstrip())
            guarded = False
            for j in range(n - 2, -1, -1):
                prev = lines[j]
                if not prev.strip() or prev.strip().startswith("//"):
                    continue
                pind = len(prev) - len(prev.lstrip())
                if pind < ind:
                    guarded = bool(re.search(
                        rf"if\s+array\.size\({arr}\)\s*>\s*0", prev))
                    break
            if not guarded:
                bad.append(f"{f.name}:{n} ({arr})")
    check("all loops fenced", bad == [], bad)

    print("5) the drawn chain is not silently emptied")
    # the chain copy loops are the ones that crashed; make sure each side of
    # each file has the fence, not just the bull side
    missing = []
    for f in ["MT5_VARSI_v3.8.pine", "MT5_VARSI_v3.9.pine",
              "VA-RSI-Divergence-Panel.pine"]:
        txt = (ROOT / "strategy" / f).read_text(encoding="utf-8")
        for arr in ("chainBx", "chainSx"):
            if f"if array.size({arr}) > 0" not in txt:
                missing.append(f"{f}:{arr}")
    check("both chain sides fenced everywhere", missing == [], missing)

    print("6) PINE-REDECL: the lint rule catches a same-block re-declaration")
    from subprocess import run
    sample = (
        "n = 5\n"
        "if true\n"
        "    float pb1 = na\n"
        "    float pb2 = na\n"
        "    int   ib1 = na\n"
        "    float pb1 = n > 1 ? 1.0 : na\n"
    )
    tmp = ROOT / ".tmp_redecl.pine"
    tmp.write_text(sample, encoding="utf-8")
    try:
        proc = run([sys.executable, str(ROOT / "tools" / "pine_lint.py"), str(tmp)],
                   capture_output=True, text=True)
        caught = "PINE-REDECL" in proc.stdout
    finally:
        tmp.unlink(missing_ok=True)
    check("same-block re-declaration is reported", caught)
    # and the clean shape (declaration in an outer block) must NOT be reported
    sample2 = "n = 5\nfloat pb1 = na\nif n > 1\n    float q = 1.0\n"
    tmp2 = ROOT / ".tmp_redecl2.pine"
    tmp2.write_text(sample2, encoding="utf-8")
    try:
        proc = run([sys.executable, str(ROOT / "tools" / "pine_lint.py"), str(tmp2)],
                   capture_output=True, text=True)
        clean = "PINE-REDECL" not in proc.stdout
    finally:
        tmp2.unlink(missing_ok=True)
    check("a nested declaration is not reported", clean)

    print("7) PINE-LAZYOR: 'or array.get(a, size-1)' on an empty array is unsafe")
    sample3 = ("n = 5\n"
               "a = array.new_int()\n"
               "bool x = not (array.size(a) == 0 or 7 != array.get(a, array.size(a) - 1))\n")
    tmp3 = ROOT / ".tmp_lazyor.pine"
    tmp3.write_text(sample3, encoding="utf-8")
    try:
        proc = run([sys.executable, str(ROOT / "tools" / "pine_lint.py"), str(tmp3)],
                   capture_output=True, text=True)
        caught = "PINE-LAZYOR" in proc.stdout
    finally:
        tmp3.unlink(missing_ok=True)
    check("the -1 index trap is reported", caught)

    sample4 = ("a = array.new_int()\n"
               "f_lastI(array<int> q, int d) =>\n"
               "    array.size(q) == 0 ? d : array.get(q, array.size(q) - 1)\n")
    tmp4 = ROOT / ".tmp_lazyor2.pine"
    tmp4.write_text(sample4, encoding="utf-8")
    try:
        proc = run([sys.executable, str(ROOT / "tools" / "pine_lint.py"), str(tmp4)],
                   capture_output=True, text=True)
        clean = "PINE-LAZYOR" not in proc.stdout
    finally:
        tmp4.unlink(missing_ok=True)
    check("the ternary helper is not reported", clean)

    print("8) no live script reads a last element through or/and")
    lazy = []
    for f in ["MT5_VARSI_v3.8.pine", "MT5_VARSI_v3.9.pine",
              "VA-RSI-Divergence-Panel.pine"]:
        txt = (ROOT / "strategy" / f).read_text(encoding="utf-8")
        for n, ln in enumerate(txt.split("\n"), 1):
            if ln.strip().startswith("//"):
                continue          # the warning comment itself quotes the pattern
            if re.search(r"\b(or|and)\b[^()]*array\.get\([^)]*array\.size", ln):
                lazy.append(f"{f}:{n}")
    check("no unsafe last-element read", lazy == [], lazy)

    print("8b) PINE-RETTYPE: a return type on a user function is illegal")
    tmp8 = ROOT / ".tmp_rettype.pine"
    tmp8.write_text("float f_x(float a) =>\n    a * 2.0\n", encoding="utf-8")
    try:
        proc = run([sys.executable, str(ROOT / "tools" / "pine_lint.py"), str(tmp8)],
                   capture_output=True, text=True)
        caught = "PINE-RETTYPE" in proc.stdout
    finally:
        tmp8.unlink(missing_ok=True)
    check("'float f(...) =>' is reported", caught)
    tmp8b = ROOT / ".tmp_rettype2.pine"
    tmp8b.write_text("f_x(float a) =>\n    a * 2.0\n", encoding="utf-8")
    try:
        proc = run([sys.executable, str(ROOT / "tools" / "pine_lint.py"), str(tmp8b)],
                   capture_output=True, text=True)
        clean = "PINE-RETTYPE" not in proc.stdout
    finally:
        tmp8b.unlink(missing_ok=True)
    check("a typed parameter list is fine", clean)

    print("9) the linter recognises a plain function with typed parameters")
    sample5 = ("f_a(x) =>\n"
               "    x\n"
               "f_b(float y) =>\n"
               "    y * 2.0\n"
               "z = f_b(1.0) + f_a(2.0)\n")
    tmp5 = ROOT / ".tmp_fntyper.pine"
    tmp5.write_text(sample5, encoding="utf-8")
    try:
        proc = run([sys.executable, str(ROOT / "tools" / "pine_lint.py"), str(tmp5)],
                   capture_output=True, text=True)
        ok = "UNKNOWNFN" not in proc.stdout
    finally:
        tmp5.unlink(missing_ok=True)
    check("typed signature is a known function", ok)

    print()
    if FAILS:
        print(f"{len(FAILS)} FAILED: {FAILS}")
        return 1
    print("array-guard tests passed")
    return 0


if __name__ == "__main__":
    sys.exit(main())
