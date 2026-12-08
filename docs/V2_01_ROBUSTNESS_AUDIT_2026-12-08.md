# V2-HYPOTHESIS-01: financial robustness audit (D-127, 2026-12-08)

## Methods (fixed before any audit figure was computed)

- Same frozen signals, configurations and 99 stocks. No new configuration, parameter or filter.
- **Reproduction first:** the audit's walk-and-price code must equal the frozen calculator on every trade of the four
  original runs, or the audit stops.
- **Corrected costs:** levels, the 3% check, the R unit and the trade list come from the primary setting. Low-cost and
  stress then change only fees and slippage on those same trades. A variant anchored on the unslipped open is a check.
- **Strictly intraday:** same entry, stop and 2R target; anything still open is sold at the OPEN of the entry session's
  last 5m candle (15:55). An entry on that last candle is skipped. The closing price is shown only as a bound.
- **Overnight split:** exit minus entry = movement inside regular sessions + gaps from a close to the next open.
- **Attribution:** differences between existing views only, on (stock, signal close, stop).
- Everything below is **post hoc** on data already seen. Under 30 completed trades is descriptive only.
