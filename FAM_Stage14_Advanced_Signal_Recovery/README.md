# Reproduce Stage 14.1
Prerequisites: Git with access to the four pinned commits (see report), Python 3.10+, numpy, pandas, scipy, Pillow with RAQM, reportlab, Info-ZIP zip, Noto Sans Arabic and DejaVu Sans fonts. Allow ~15 GB scratch space (raw output larger than compressed archives). Run from a separate clean working directory; do not modify the repository's main branch. Set REPO to your local clone, WORK to a NEW scratch folder (do not reuse cached done.json across revisions), and OUT to this package absolute path.
```sh
mkdir -p "$WORK" "$OUT/results"
python "$OUT/scripts/01_extract.py" "$REPO" "$WORK" "$OUT/results"
python "$OUT/scripts/02_reconstruct.py" "$WORK" "$OUT/results"
python "$OUT/scripts/03_forensics.py" "$OUT/results"
python "$OUT/scripts/04_time_and_schema.py" "$OUT/results"
python "$OUT/scripts/05_atlas.py" "$WORK" "$OUT"
python "$OUT/scripts/06_run_comparison.py" "$OUT/results"
```
01 reads all ZIP members and verifies CRC through zipfile, SHA-256 and Git blob identifiers. Extracts only required members; journals streamed and parsed, then temporary copies removed. Raw originals in Git are untouched. The frozen journal parser was copied for reproducibility. 04 checks timestamps in the reference matrix only, not every raw tick. No new MT5 simulation, no invented outcome, no filtering strategy implementation. Matrix contains state and outcome columns; do not train blindly. See results/19_matrix_schema.csv.
