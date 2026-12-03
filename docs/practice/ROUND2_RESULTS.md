# Round 2 results: my chart reading vs the coded engine, 30 blind sessions (2026-12-03)

Protocol: [ROUND2_PROTOCOL](ROUND2_PROTOCOL.md), pre-registered in commit 3870727 (selection sha256 `80b519b9…`).
All 30 sessions were completed in date order. Every 15m bar was revealed only after a decision was
recorded in the hash-chained journal. Engine v1/v2 were computed afterwards on the same 30 symbol-days
with the same hold rule. Journals, charts and trade files are private
(`~/TradingLab_Data/experiments/round2_20261203/`).

## Result
| Trader on the same 30 symbol-days | Trades | Wins | Sum R | Mean R | SAR 1,000 → (zero commission) | Max DD | 5 % halt |
|---|---|---|---|---|---|---|---|
| **Me (blind discretionary)** | **5** | 2 | **+1.34** | +0.27 | **1,014.46** | 2.8 % | not reached |
| Engine v1 | 25 | 8 | −3.50 | −0.14 | 911.61 at halt | 8.8 % | halted 14 Jul |
| Engine v2 | 20 | 5 | −12.96 | −0.65 | 916.81 at halt | 8.3 % | halted 14 Jul |

With fees, my 5 trades end at SAR 974 (0.5 %, min USD 0.50) and SAR 941 (USD 1.99 minimum), and both
breach the 5 % halt on 14 Aug. Fees still decide the outcome at SAR 1,000.

**Five trades are descriptive only, and every gap between the rows is within one trade.** Two
overnight gaps dominate the totals: NFLX 14 Jul (engine −7.04R, a tiny stop gapped through) and INTC 3 Aug
(engine +7.46R, my +2.34R, a gap past the target). Without those two days:

| | Trades | Sum R | Mean R | Median R |
|---|---|---|---|---|
| Me | 4 | −1.00 | −0.25 | −1.0 |
| Engine v1 | 23 | −3.91 | −0.17 | −1.0 |
| Engine v2 | 19 | −5.91 | −0.31 | −1.0 |

Both engine halts on 14 Jul come from the NFLX trade alone. I held trades overnight too (INTC, GOOGL), so I
carried the same gap risk; my structural stops were wider, which limits it but does not remove it.

## What the 30 sessions suggest about why my reading differed (hypotheses, not findings)
1. **Most of the difference is that I traded less.** On the 5 days I traded, v1 made +9.46R (+2.0R
   without the INTC gap). On the 20 days I declined, v1 lost −12.96R (−5.91R over 19 without the
   NFLX gap); v2 lost −14.96R (−7.91R without it). That is consistent with selectivity helping, but it rests on
   a handful of trades.
2. **Why I said no (25 sessions), checked against the journals:**
   - **Price never touched the buyer zone I wrote before the open** (12 sessions). The engine treats almost every symbol-day as "at a zone".
   - **No room for 2R below the next seller** (about 9). This rule was **not among my six pre-registered rules**. I adopted it at session 1, borrowed from the engine's own veto. Round 1 found seller vetoes unhelpful, and the teacher scales size rather than refusing. So it is **not** offered as the source of any edge.
   - **My zone broke with no reclaim** (3: ADBE 23 Jul, AMD 19 Aug, AVGO 25 Aug).
   - **Results day** (MSFT 30 Jul).
3. **My losses:**
   - **PG 5 Aug** was a bare range-top break with no engulfing, selling or volume candle behind it. It is not a pattern, and I stopped doing it.
   - **GOOGL 7 Aug and INTC 14 Aug** were valid patterns («إغلاق أعلى شمعة بيعية», «الإغلاق أعلى شمعة الكميات»), both stopped.
   - **One deviation from rule 4:** the INTC 3 Aug winner used the pattern low as the stop, because the day-low stop would have exceeded 3 %.
4. **Tiny stops and overnight gaps** produced the engine's worst losses (−7.04R NFLX, −2.16R AMZN, −1.77R ADBE). This fits the round 1 finding that stops under 1× ATR lose.
5. **Cost of trading less:** 0.17 trades per session. Even at a positive mean, SAR 1,000 at 1 % risk earns about SAR 13 per 30 sessions. Fees still dominate.

## What I learned about the method (not converted into code)
- **The teacher's chart examples:** I read 26 post texts and viewed about 13 charts, sampled from 1,357 eligible
  X learning-split posts and 128 eligible teacher Telegram posts. Holdout ids and image hashes were filtered first. His entry line is the high of the reference candle (engulfed, selling or volume candle).
  His stop is a structural low (day low, base low), not the pattern's micro-low. He calls
  close-to-the-line stops risky (مجازفي). He scales in when a second selling candle sits just above
  rather than refusing the trade. His public posts are nearly all winners, so they show his reading
  but not his hit rate.
- **In my sessions**, the reading that mattered most was the **pre-open plan**: one buyer zone, the
  seller above it, and the room between them. Most good decisions were made before the first 15m bar.
- **Where I was wrong or too rigid:**
  - **AVGO 6 Aug:** I missed a clean opening reversal because I had no order in place.
  - **AMD 29 Jul:** I cancelled a fakey because its true stop exceeded 3 %; the move went on without me.
  - **The 2R-under-seller rule:** applied strictly, it rejected setups the teacher would take with smaller size.

## Integrity notes
- **Tool flaws found mid-run and fixed in code (commit after the sessions):**
  - A standing order stayed alive after its stop traded. I caught this by hand in AMD 29 Jul and cancelled before the fill.
  - There was no "buy at next open" action.
  - Neither changed a recorded decision.
- **Decision granularity:** 120 recorded decisions for 780 bars (median 6 bars per decision, maximum 23, only 8
  single-bar steps). Many steps ran under a standing order or an open trade, which is a legitimate
  pre-commitment. Many "wait" steps also covered several bars, and some were displayed only in part.
  In 17 sessions price touched my zone inside a multi-bar step. So "record before every candle" was met as
  "no bar revealed without a prior journaled decision", **not** as a fresh decision on every candle.
  A stricter run would step one bar at a time throughout.
- **AVGO 2 Jul** was initialised, failed on a missing image library, and was deleted and re-initialised **before any bar was revealed**.
- **Earlier symbol-days could be seen on later daily charts.** Decisions already in the hash-chained journal could not change.
- **Period A contamination:** I had seen Period A *aggregate* statistics in round 1, but not these bars.
