# Reproduce Stage 15 (research only)
Python 3, pandas, numpy, scipy, scikit-learn. Run from repository workspace with Stage14.1 fully extracted as D, and the 15 raw run directories as W (each Build/Files with R34B/R35C/Limits). O is empty output directory.
```sh
D=FAM_Stage14_Advanced_Signal_Recovery
W=stage14_1_work
P=FAM_Stage15_PostEntry_Risk_Research
O="$P/results"
mkdir -p "$O"
python "$P/scripts/01_landmarks.py" "$D" "$W" "$O"
OPENBLAS_NUM_THREADS=1 python "$P/scripts/02_predict.py" "$O"
python "$P/scripts/03_risk_and_audit.py" "$D" "$W" "$O"
python "$P/scripts/04_mechanistic_probes.py" "$O"
python "$P/scripts/05_pending_order_contract.py" "$D" "$W" "$O"
```
Stage14.1 complete archive from prior report; raw source commits 4886498ca31110bdab59976b5afdb5316663d692 and 245836287f0590816dbdf2f253f8e6997e01f371. Full research bundle includes compressed panels. No market outcomes fabricated; no EA modification or new MT5 execution.
