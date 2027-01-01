#!/usr/bin/env bash
set -euo pipefail
if [ "$#" -ne 3 ]; then echo 'usage: run_stage37.sh EXTRACT_ROOT STAGE36_3_DIR OUTPUT_DIR' >&2; exit 2; fi
here=$(cd "$(dirname "$0")" && pwd)
raw=$(realpath "$1"); a0=$(realpath "$2"); mkdir -p "$3"; dest=$(realpath "$3")
(cd "$raw"; sha256sum -c "$a0/EXTRACTED_SHA256.txt")
python3 "$here/instrument.py" "$a0/reconstruct_a0.cpp" "$dest/observer.cpp" f9926f0b5c4e17a4491a6b3f34f2c86991a1767f8b9939dcc199c364cf73d130
g++ -std=c++17 -O2 -ffp-contract=off -I"$here" "$dest/observer.cpp" -o "$dest/observe"
S37_OUT="$dest" "$dest/observe" "$raw"/FAM_HIST_EXPORT_V13_FULL/XAUUSD_M1_20[12][0-9].csv > "$dest/generated.csv" 2> "$dest/run.log"
echo "b1a20a69f54bd3d245ee5f876466add7ef22b01bc56f8899304718683811a37b  $dest/generated.csv" | sha256sum -c -
python3 "$here/verify_witnesses.py" "$raw/FAM_HIST_EXPORT_V13_FULL" "$dest/witnesses.csv" "$dest/WITNESS_VERIFICATION.json"
python3 "$here/summarize.py" "$dest" "$dest"
