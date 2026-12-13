---
type: traceability
task: TL-MAC-001
date: 2026-12-13
status: IMPLEMENTED and TESTED offline on synthetic candles. The reading of each teacher unit is Claude's and is NOT independently validated.
code: atie/methodology.py
---
# Teacher source to agent capability

Every unit id below exists in the knowledge library with authority AA_ORIGINAL (checked 2026-12-13). The words stay in the private library; this file cites ids only.

## Buy zones (`pretrade.zone.rule_id`)

The agent names the frame (5, 15, 60, daily, weekly), the origin candles, `lo` and `hi`. The host checks that they are real closed candles and real prices, that the formation happened in the claimed order before the pattern, that no close below `lo` invalidated the zone, and that the pattern reached it.

| rule_id | teacher units | what the host checks |
|---|---|---|
| zone.broken_high | AAL.L1.004.05, AAL.L2.005.00, MSG.968 | a top, later closed above; price returns |
| zone.prior_low | AAL.L1.004.02, AAL.L2.005.00, MSG.1975 | a bottom, price rose from it and returns |
| volume.definition | AAL.L1.004.02, AAL.L1.004.03, MSG.868 | more volume than the candle before; later close above; returns |
| candle.prominent_buy | AAL.L1.004.03, AAL.L1.004.04, MSG.1264, MSG.2446 | buying candle by his percent for the frame; price rose and returns |
| candle.gap_down_buy | MSG.997, MSG.1000, MSG.1264 | opens below the previous low, rises at least 3% from the open; previous close may be the lower line |
| candle.sell | AAL.L1.004.06 | strong selling candle whose high was later closed above |
| pattern.engulf_bull (as zone) | AAL.L2.005.00, MSG.1264, MSG.868 | bullish engulfing; price rose and returns |
| zone.fib | AAL.L1.004.09, AAL.L1.004.08 | wave low then wave high named by the agent; 50 or 61.8 |
| zone.uptrend | AAL.L2.005.00, AAL.L1.004.01 | higher low and higher high named by the agent; price returns to the later low |
| zone.current | AAL.L1.003.02, AAL.L1.004.07 | only with volume.above or pattern.above_sell on that key candle |

## Bullish patterns (`pretrade.trigger.rule_id`, 5, 15 or 60 minutes)

The first candle in `trigger.candles` is the key candle; `trigger.at` completes the pattern with a close above the line.

| rule_id | teacher units | specific requirement checked |
|---|---|---|
| pattern.fakey | MSG.2429, AAL.L3.011.08, AAL.L3.011.09 | at least one inside candle, then the mother's low broken, then a close above its high |
| pattern.inside | AAL.L3.010.06, AAL.L3.010.09 | inside candle(s), then a close above the mother's high |
| pattern.engulf_bull | AAL.L3.011.00, .01, .02, MSG.853, MSG.2296 | complete at its own close; no later confirmation |
| pattern.failed_bear | AAL.L3.011.02, .03 | the key candle is a bearish engulfing; close above its high |
| pattern.pin | AAL.L3.011.03, .04, .05 | long lower wick; close above its high |
| pattern.doji_bull | MSG.5666, MSG.2296 | doji; close above its high |
| pattern.above_sell | AAL.L3.010.06, .10 | key is a selling candle; close above it |
| volume.above | AAL.L3.010.06, AAL.L1.004.07, MSG.868 | key has more volume than the candle before; close above it |
| pattern.broken_buy | AAL.L3.010.05, AAL.L3.011.06, MSG.2385 | the buying candle's low broken first; a close above alone is not a pattern |
| pattern.false_break | AAL.L3.010.04 | an earlier low broken, then a close above the breaking candle |

`pattern.div_bull` (AAL.L3.011.10) is supporting evidence only and is refused as an entry pattern.

Gap rule for selling and volume candles: MSG.4232. Stop at the lowest point between the line and the close above it: MSG.2137, MSG.2367. Pattern fails only on a close below that point: MSG.2482. Lower frames allowed with more risk: MSG.4769, MSG.1919.

## Readings used where he gave words and no number (engineering, challengeable)
- "Buying" or "selling" candle: his percent per frame (1% on 5m and 15m, 3% on 60m and daily, 10% weekly), with a 4% leniency on the threshold (AAL.L3.010.10).
- Volume candle: more volume than the one candle before.
- A top or bottom: not exceeded by either neighbouring candle.
- "Price rose from it": a later close above the candle's high (or its close, for buying candles).
- Pin: lower wick longer than both the body and the upper wick. Doji: body less than half the range.
- A later return is counted only after price has first left the zone.
