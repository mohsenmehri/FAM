# Wolf M-A source-version audit

The remote `main:1.txt` was fetched via GitHub on 2026-12-05 (blob `d5f8007acebd7fd1e07c62d38370de9b79a3cca4`). `Wolf_MA_v4_3_original.pine` is its byte-for-byte snapshot. The branch's local `1.txt` is v4.1 (blob `b6567a83b7322f11263dd9ac54eeb7e0c8f4bb16`), the baseline mistakenly used for `Wolf_MA_Violet_Emerald.pine`.

The two engines are not interchangeable. The main version has a substantially different structure engine, 6 structure profiles and additional HTF lock, internal structure, IDM, MSS, asymmetric pivots, ATR ZigZag and Fibonacci anchor options. Adding input labels alone to the earlier version would not implement these features. The v4.3 snapshot is unmodified; it is not verified or merged with the decision dashboard. Its original trading and alert behavior is also not validated by the tests.

A simple variable-name inventory finds the following original inputs absent from the older dashboard version (it does not prove that common-name inputs have equivalent behavior):

- `atrPivLeft`
- `atrPivRight`
- `atrZzColor`
- `atrZzHistoryNbr`
- `atrZzMult`
- `displayMode`
- `dualIntMinAtr`
- `dualIntPivLen`
- `dualSwingPbAtr`
- `dualSwingPbBars`
- `dualSwingPbPct`
- `dualSwingPivL`
- `dualSwingPivR`
- `enableDualCustom`
- `enableIdmCustom`
- `enableMssCustom`
- `fiboAnchorMode`
- `fiboPriceSource`
- `htfSwingLock`
- `htfSwingTF`
- `idmLineColor`
- `intBearColor`
- `intBullColor`
- `internalHistoryNbr`
- `mssBearColor`
- `mssBullColor`
- `mssDispMult`
- `mssFvgLookback`
- `mssMinScore`
- `mssSweepLookback`
- `mssWeakDisplay`
- `showAtrZzConfDot`
- `showAtrZzLine`
- `showFiboAnchorGuide`
- `showIdmLine`
- `showIdmMarks`
- `showSweepMarks`
- `structMethod`
- `structMinPbAtr`
- `structMinPbPct`
- `structPbBars`
- `structPivotLen`
- `structPivotRight`
- `structProfile`
- `sweepMarkColor`
- `sweepUpdatesTarget`

## Next integration

Port the dashboard and verified safety improvements onto the v4.3 engine, not just the profile selector. Verify the definition, defaults, option values and actual usage of each input; compare visuals and signals across all six profiles and both markets. TradingView compilation, Replay and realtime checks remain required; no claim that all existing options are correct is supported yet. Preserve this snapshot and the earlier dashboard separately until integration is validated.
