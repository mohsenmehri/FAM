# Wolf M-A — Decision Desk

Derived from `1.txt`. This is a rule-based indicator, **not** a strategy, financial advice, trained AI, or a validated predictor. The score is not a win probability; no profit or safety guarantee is made. The source file `1.txt` is unchanged.

## Dashboard

- `DECISION` is the last confirmed chart bar's existing signal: LONG only for a strong long score, SHORT only for a strong short score, otherwise WAIT. A weak or conflicting score produces WAIT. The displayed live safety check may revoke a prior decision when the required macro data becomes mixed, stale, missing, or the market is unsupported. The timestamp is the chart bar close in the exchange timezone, not the time of a trade.
- `WHY` describes the threshold or block; TREND/BIAS, HIGHER TF and MACRO RULE are snapshots from that close. HTF can be UNAVAILABLE or CONFLICT even when a net-score decision is directional; check it independently. The dashboard does not require HTF alignment and does not include spread, depth, exchange order status or execution costs.
- DATA STATUS and the DXY / BTC.D / TOTAL / TOTAL2 / USDT.D or US10Y / VIX rows show current contextual directions, which can change intrabar. UP/DOWN mean price and EMA are above/below and the EMA has the same slope; MIXED is neither. STALE and NO DATA are not directions. DXY is informational in Crypto mode, not a causal rule in the decision score. BTC.D is not a direct BTC price signal.
- Auto detects XAU/GOLD, crypto symbols and common crypto ticker prefixes. It cannot cover every broker symbol; use the explicit Market Mode when needed. Existing TradingView indicator instances may retain old inputs; set mode to Auto or reset inputs. In explicit Gold/Forex mode, non-gold use requires the opt-in and is unvalidated. v4.4: Auto officially supports Crypto, Gold and Forex symbols; stocks/indices in Auto are unsupported (desk blocked, panel shows "Unsupported symbol in Auto") unless manually mapped via Market Mode.
- Default MTFs 30m, 1h, 4h and 1D suit chart TFs up to 15m. Equal/lower requested TFs are masked. MTF macro/structure synchronization across sessions and gaps remains unverified. The last-confirmed snapshot does **not** prove non-repainting.
- Required macro values must be non-mixed and no older than the greater of one hour (configurable) or three TF durations. Many WAIT results are possible, especially on 24/7 crypto during traditional-market closures. This age limit is a heuristic, not proof of fresh market data. DXY is only contextual for Crypto and is not required for its macro gate.
- The two table positions and text size can be adjusted. Rounded/glass styling from the concept art is not available in Pine. Fibonacci defaults to selected key levels; choose All enabled to restore all individually selected levels. Label spacing hides overlapping labels only, not lines.
- OB needs volume unless the optional range fallback is enabled; candle range is not volume. Alert SL/TP are illustrative levels, not orders.

## Verification required

The `unittest` checks are static and cannot compile Pine or execute TradingView. Test the script on live charts and Bar Replay for both crypto and gold, market closures, missing symbols, timeframe changes, alerts, and table visibility. Historical and realtime data may differ. The decision logic is not backtested or calibrated, nor are its results validated against live execution.
