# Practical demonstration: Abu Abdullah's method, bar by bar (2026-12-03)

**Protocol.** Four sessions were drawn at random (seed 20261203) from the 1,175 symbol-days in Jul–Sep 2026 where the previous close sat at or near a higher-timeframe buyer zone. That period is after my training cutoff, and the list was saved with its hash (`selection.json`, sha256 `f450475e…`) before any session was opened. In each session I read the weekly and daily charts as they stood before the open, then revealed 15m bars one at a time. At each event I looked at the 15m and 5m views and wrote my decision into a hash-chained journal (all four chains verify) before the next bar could be shown. Two readers made decisions side by side. **Engine v1** is the frozen deterministic code; **Analyst** is me, reading the same charts.

| Session | Higher-timeframe reading (before the open) | Engine v1 | Analyst (me) |
|---|---|---|---|
| **AVGO 15 Sep** | Weekly: price is back in April's weekly buying candle (~310–372), so this is an opposite zone. Daily: downtrend, and yesterday was a −3 % selling candle. | Enter 09:45 on the opening bar's false break. **−1R** | Skipped that entry because it sat inside yesterday's daily selling candle («تحقق سلبية»). Entered at 14:00 on a bullish engulfing at the top of the weekly bottom candle (338.90), stop 337.85. Gap-up next morning above target. **+3.1R** (+2R at target price) |
| **ADBE 28 Sep** | Opposite zone: the Jul-29 buying-candle gap plus 50–61.8 % Fib. Last week's daily selling candle sits right overhead (~238). | Inside bar + failed bearish engulfing, stop 0.37 %. **−1R** | Entered with the engine. Shortly after, price closed above the −4.4 % opening selling/volume candle. Stopped out anyway. **−1R** (stop sat inside the consolidation noise) |
| **DIS 7 Jul** | The true buyer zone (March bottom 92.2–94.2) was not reached. A seller zone sits less than 1 % overhead. Predicted: no trade. | Fakey whose mother was the previous session's bar, completed on the gap-up opening bar, entered inside the seller zone. **−1R** | **No trade** (correct) |
| **JPM 4 Sep** | Daily uptrend, but price was heading into the August top (a seller zone), so the call was to wait for a pullback to the 351–358 buyer zone. | Marginal false break at 10:30. **−1R** | After the predicted rejection from the top, entered at 11:45 on a bullish engulfing in the daily zone. **+2R**. *(My decision on the engine's 10:30 entry is void: my scripted loop showed the next bar before I recorded it. Logged as a protocol deviation.)* |

**Totals.** Engine v1: 4 trades, 0 wins, **−4R**. Analyst: 3 trades, 2 wins, **+4.1R**. That is far too few trades to judge the edge; the simulation does that.

## What the demonstration exposed in the coded method (defects, logged before the simulation)
- **D1 Buying inside a seller zone.** v1 vetoes a seller zone only if it lies *above* the entry. It still bought inside fresh daily selling candles (AVGO, DIS). The teacher's rule is that sell zones are «تحقق سلبية أو انتفاء إيجابية», and buying there contradicts it.
- **D2 Pattern window too short.** v1 looks back only 10 bars, so it missed the close above the opening selling/volume candle 13 bars later (ADBE).
- **D3 Unbounded zone width.** Weekly zones 9–20 % wide made 1,175 of about 1,430 symbol-days count as "at a zone". A zone that wide carries no information.
- **D4 Patterns built on the previous session.** Three of four engine entries came on the opening bar or the bar after it, from mothers formed in the previous session. Gaps are ignored by the rule, but the opening bar is the noisiest bar of a US session.
- **D5 Stop inside noise.** Stops of 0.3–0.4 % are about one 15m bar range in megacaps and get swept (ADBE).

Charts and hash-chained journals: `~/TradingLab_Data/experiments/practice_20261203/demo/` (private, not committed). Reproduce: `python -m practice.select_sessions` (seed 20261203), then `python -m practice.replay init/step/note/view`.
