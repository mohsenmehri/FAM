#!/usr/bin/env python3
"""
verify_remote.py — check that the file on GitHub is really the one we mean.

Why this exists: the sandbox checkout can be re-created from the base commit, so
a `git log` here can say one thing while the branch on GitHub says another (or
the user's editor holds an older copy). Before handing out a raw link, this
script fetches the SAME bytes from the remote branch and compares them with the
local file, then prints the link plus a fingerprint.

Usage:  python3 tools/verify_remote.py [branch]
Exit:   0 when every checked file matches, 1 otherwise.
"""

import base64
import hashlib
import json
import re
import subprocess
import sys

FILES = [
    "strategy/MT5_VARSI_v3.9.pine",
    "strategy/VA-RSI-Divergence-Panel-v4.pine",
]
REPO = "mohsenmehri/FAM"
BRANCH = sys.argv[1] if len(sys.argv) > 1 else "arena/d376385e-fam"

# lines that must NOT exist in the delivered scripts any more
FORBIDDEN_PATTERNS = [
    ("return type on a user function", "float f_tdivQ("),
]

RE_LOOP = re.compile(r"^\s*for\s+\w+\s*=\s*0\s+to\s+array\.size\((\w+)\)\s*-\s*1")
RE_GUARD = re.compile(r"^\s*if\s+(?:array\.size\((\w+)\)\s*>\s*0|not\s+array\.size\((\w+)\)\s*==\s*0)")


def unguarded_array_loops(text):
    """A `for i = 0 to array.size(a) - 1` loop crashes on an empty array.

    Pine still runs the first iteration, then reads index 0 of a zero-length
    array. The only safe form is a preceding `if array.size(a) > 0` on the same
    array, in the same block (same or shallower indent). Reporting the bare loop
    without looking for that guard is a false positive.
    """
    out = []
    lines = text.split("\n")
    for n, line in enumerate(lines):
        m = RE_LOOP.match(line)
        if not m:
            continue
        arr = m.group(1)
        indent = len(line) - len(line.lstrip())
        guarded = False
        for back in range(n - 1, max(n - 12, -1), -1):
            prev = lines[back]
            if not prev.strip() or prev.strip().startswith("//"):
                continue
            g = RE_GUARD.match(prev)
            if g and arr in (g.group(1), g.group(2)):
                gindent = len(prev) - len(prev.lstrip())
                if gindent < indent:        # the `if` owns this loop
                    guarded = True
                break
        if not guarded:
            out.append((n + 1, line.strip()))
    return out

TYPES = ("float", "int", "bool", "string", "color", "void")


def gh_api(path):
    out = subprocess.run(["gh", "api", path], capture_output=True, text=True)
    if out.returncode != 0:
        raise SystemExit(f"gh api failed for {path}\n{out.stderr[:400]}")
    return json.loads(out.stdout)


def local_sha(path):
    with open(path, "rb") as fh:
        return hashlib.sha256(fh.read()).hexdigest()


def remote_bytes(path):
    # 1 MB+ files come back with "content": "" and must be fetched via the blob
    meta = gh_api(f"repos/{REPO}/contents/{path}?ref={BRANCH}")
    if meta.get("content"):
        return base64.b64decode(meta["content"])
    blob = gh_api(f"repos/{REPO}/git/blobs/{meta['sha']}")
    return base64.b64decode(blob["content"])


def main():
    head = subprocess.run(["git", "rev-parse", "--short", "HEAD"],
                          capture_output=True, text=True).stdout.strip()
    branch_sha = gh_api(f"repos/{REPO}/branches/{BRANCH}")["commit"]["sha"]

    print(f"local HEAD      : {head}")
    print(f"remote {BRANCH}: {branch_sha[:7]}")
    if not branch_sha.startswith(head):
        print("  NOTE: local HEAD and the remote branch differ.")
        print("        The remote is what the links point at, so it is the one")
        print("        that matters. Run: git fetch && git reset --hard origin/" + BRANCH)
    print()

    bad = 0
    for path in FILES:
        local = open(path, "rb").read()
        remote = remote_bytes(path)
        same = hashlib.sha256(local).hexdigest() == hashlib.sha256(remote).hexdigest()
        digest = hashlib.sha256(remote).hexdigest()[:12]
        print(f"{path}")
        print(f"  sha256(remote) : {digest}   {len(remote)} bytes")
        print(f"  identical      : {'YES' if same else 'NO — the remote copy is different'}")
        if not same:
            bad += 1
        text = remote.decode("utf-8", "replace")
        for name, needle in FORBIDDEN_PATTERNS:
            if needle in text:
                print(f"  PROBLEM        : remote still contains '{needle}'  ({name})")
                bad += 1
        for lineno, code in unguarded_array_loops(text):
            print(f"  PROBLEM        : line {lineno}: loop over an array with no size guard: {code[:50]}")
            bad += 1
        # a generic sweep for "float f_name(...) =>"
        for line in text.split("\n"):
            st = line.strip()
            if st[:1].isalpha() and "=>" in st and "(" in st:
                head_tok = st.split(" ", 1)[0]
                name_part = st.split("(")[0]
                if head_tok in TYPES and len(name_part.split()) >= 2:
                    print(f"  PROBLEM        : return type on a function: {st[:60]}")
                    bad += 1
        print(f"  link           : https://github.com/{REPO}/blob/{branch_sha[:7]}/{path}")
        print()

    if bad:
        print(f"{bad} problem(s) found — do NOT hand out the links yet.")
        return 1
    print("remote files verified: what you link to is what was tested.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
