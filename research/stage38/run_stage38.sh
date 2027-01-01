#!/usr/bin/env bash
set -euo pipefail
# raw is Stage36.2 extraction root, a0 is Stage36.3 directory, generated and witnesses
# are regenerated outputs of stages 36.3 and 37; ref is the frozen enriched S18 CSV.
if [ "$#" -ne 6 ]; then echo 'usage: run_stage38.sh EXTRACT_ROOT STAGE36_3_DIR A0_GENERATED_CSV ENRICHED_S18_CSV STAGE37_WITNESSES_CSV OUTPUT_DIR' >&2; exit 2; fi
here=$(cd "$(dirname "$0")" && pwd)
raw=$(realpath "$1"); a0=$(realpath "$2"); gen=$(realpath "$3"); ref=$(realpath "$4"); w=$(realpath "$5"); mkdir -p "$6"; dest=$(realpath "$6")
(cd "$raw"; sha256sum -c "$a0/EXTRACTED_SHA256.txt")
python3 "$here/prepare_a0.py" "$a0/reconstruct_a0.cpp" "$dest/a0_frozen_functions.h"
g++ -std=c++17 -O2 -ffp-contract=off -I"$dest" "$here/replay.cpp" -o "$dest/replay"
mkdir -p "$dest/full" "$dest/prefix"
"$dest/replay" "$dest/full" "$raw"/FAM_HIST_EXPORT_V13_FULL/XAUUSD_M1_20[12][0-9].csv
PREFIX_BARS=1500000 POISON_TAIL=1 "$dest/replay" "$dest/prefix" "$raw"/FAM_HIST_EXPORT_V13_FULL/XAUUSD_M1_20[12][0-9].csv
python3 "$here/prefix_compare.py" "$dest/full/signals.csv" "$dest/prefix/signals.csv" "$dest/PREFIX_PARITY.txt"
python3 "$here/verify_replay.py" "$raw/FAM_HIST_EXPORT_V13_FULL" "$dest/full/signals.csv" "$dest/full/run_stats.csv" "$dest/REPLAY_VERIFICATION.json"
python3 "$here/analyze.py" "$dest/full" "$gen" "$ref" "$w" "$dest"
