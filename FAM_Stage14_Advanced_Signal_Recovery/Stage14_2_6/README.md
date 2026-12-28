# Stage 14.2–14.6 reproducibility
Run using the COMPLETE Stage14.1 package (34 manifest entries; missing large GitHub-only files must be restored from user's complete archive), and the extracted raw working directory created with Stage14.1 scripts/01_extract.py (not committed; pinned sources in prior report). Requires Python 3.10+, pandas, numpy, scipy. Do not alter main or MQ5/SET. All candidates are historical masks.
```sh
D=/absolute/path/FAM_Stage14_Advanced_Signal_Recovery
W=/absolute/path/stage14_1_work
O="$D/Stage14_2_6/results"
python "$D/Stage14_2_6/scripts/01_features_forensics.py" "$D" "$O"
python "$D/Stage14_2_6/scripts/02_ladder.py" "$D" "$W" "$O"
python "$D/Stage14_2_6/scripts/03_discovery.py" "$O" "$D"
python "$D/Stage14_2_6/scripts/04_validation.py" "$O"
python "$D/Stage14_2_6/scripts/05_adversarial_review.py" "$D" "$W" "$O"
```
The feature panel is logged at/as of signal except RX fill-only analysis separated in file 35; post-entry states in 29–35 and outcome contract in 23 are not predictor inputs. Read 37_candidate_registry.csv for all definitions and 38_candidate_decisions.csv.gz for decisions by signal. 41_monthly_components.npz uses ordinary numeric/string arrays, can load with numpy.load(allow_pickle=False). Data-driven hypothesis design on previously seen history; chronological tests not genuine untouched OOS. No production filter winner. Stage15 is not implemented. Full package manifest includes outputs but not the manifest itself; generated binary NPZ ZIP metadata may vary on regeneration.
