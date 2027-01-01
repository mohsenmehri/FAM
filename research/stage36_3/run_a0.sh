#!/usr/bin/env bash
# Inputs already extracted and verified by Stage36.2; run read-only.
set -euo pipefail
if [ "$#" -ne 4 ]; then echo 'usage: run_a0.sh EXTRACT_ROOT FROZEN_S18_CSV STAGE24_ZIP OUTPUT_DIR' >&2; exit 2; fi
here=$(cd "$(dirname "$0")" && pwd)
raw=$(realpath "$1"); ref=$(realpath "$2"); package=$(realpath "$3")
mkdir -p "$4"; dest=$(realpath "$4")
(cd "$raw"; sha256sum -c "$here/EXTRACTED_SHA256.txt")
echo "0ff4bf279b9831da88f860639ab3a2672da347dd6e95d8d38bf332e0e1ac7fe3  $ref" | sha256sum -c -
echo "b372c823002a3c407fb666d8fcb5f17284d5813a31df27c39787bfb488fffce7  $package" | sha256sum -c -
unzip -p "$package" '*/src/*.mq5' | sha256sum | grep -q '^c55a91018089f8858c655d1af4d914f3f88dbf52ee732db577648ccafdcb13a5 '
unzip -p "$package" '*/sets/*.set' | sha256sum | grep -q '^ce33a1438f6736398a02fd96d96b8e1e3581f94dc5ab3d62750c89ceb1ac6e5c '
g++ -std=c++17 -O2 -ffp-contract=off "$here/reconstruct_a0.cpp" -o "$dest/a0"
"$dest/a0" "$raw"/FAM_HIST_EXPORT_V13_FULL/XAUUSD_M1_20[12][0-9].csv > "$dest/generated.csv" 2> "$dest/run.log"
python3 "$here/compare_a0.py" "$dest/generated.csv" "$ref" "$dest/A0_SUMMARY.json"
