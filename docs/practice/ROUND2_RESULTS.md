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

**Five trades are descriptive only.** They prove nothing about skill or edge. The 95 % interval on my
mean is roughly ±1.6R.

## Why my reading differed from the engine: what the 30 sessions show
1. **The difference is selectivity, not better entries.** On the 5 days I traded, v1 made +9.46R
   (it entered too, mostly with tighter stops, and one overnight gap went far past its target). I made
   +1.34R. On the **20 days I declined, v1 lost −12.96R** (v2: −14.96R over 16). My contribution
   was saying no.
2. **Why I said no (25 sessions):**
   - **No room to the next seller for 2R** (about 10 sessions). The engine has the same veto, but its zones are
     over-generated, so it measures room from the wrong lines.
   - **Price never came to the zone I drew before the open** (about 10). The engine treats almost every
     symbol-day as "at a zone".
   - **My zone broke and no false-break reclaim formed** (3). The engine kept buying inside breaking zones (AMD 19 Aug, ADBE 23 Jul, AVGO 25 Aug).
   - **Results day** (1): MSFT gapped 12 %. Neither engine traded it.
3. **My losers had the same weakness.**
   - **PG 5 Aug:** I bought a bare range-top break with no engulfing, selling or volume candle behind it.
     That is not a pattern, and I stopped doing it.
   - **GOOGL 7 Aug and INTC 14 Aug:** valid patterns («إغلاق أعلى شمعة بيعية», «الإغلاق أعلى شمعة الكميات»), both stopped.
4. **The engine's worst losses came from tiny stops gapped through overnight:** −7.04R on NFLX 14 Jul,
   −2.16R AMZN, −1.77R ADBE. Wider structural stops (the teacher's habit in his X examples) cap
   this damage. This agrees with the round 1 finding that stops under 1× ATR lose.
5. **Cost of my selectivity:** 0.17 trades per session. Even at +0.27R per trade, SAR 1,000 at 1 % risk
   earns about SAR 13 over 30 sessions. Selectivity improved the quality of trades but cannot make
   this account size pay.

## What I learned about the method (not converted into code)
- **The teacher's chart examples** (X learning split and Telegram, holdout IDs and image hashes filtered,
  25 read). His entry line is the high of the reference candle (engulfed, selling or volume candle).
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
- **Late-session steps covered several bars under one "wait".** I took this shortcut when price was far from
  my zone. Twice price reached my zone inside such a step (XOM 3 Sep in the last bar; PG 24 Aug did not).
  A stricter run would step one bar at a time throughout.
- **Earlier symbol-days could be seen on later daily charts.** Decisions already in the hash-chained journal could not change.
- **Period A contamination:** I had seen Period A *aggregate* statistics in round 1, but not these bars.
