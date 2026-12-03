# Discretionary operating method v1 (forward paper trading)

**Status: DRAFT. It becomes frozen in the commit that registers it in
[FORWARD_PROTOCOL](FORWARD_PROTOCOL.md) § Freeze.** After the freeze, any change creates v2. A new
version applies only to sessions whose plan is written after the version's commit. Corrections found
during evaluation go to the learning log and never alter past decisions.

**Every rule carries a class.** Each class maps to the PTDP classifications:

| Class | Meaning | PTDP classification |
|---|---|---|
| **T** | Teacher rule (Abu Abdullah) | منصوص عليها or مستنبطة |
| **U** | Teacher's universal principle | منصوص عليها or مستنبطة |
| **M** | Teacher's number set on Saudi stocks | مستنبطة, used as his default |
| **E** | TradingLab engineering assumption | إضافة هندسية |
| **I** | My own interpretation | فرضية بحثية |

**Sources:**
- [METHOD_TAXONOMY](../practice/METHOD_TAXONOMY.md)
- the registry `runtime/COURSE_RULE_REGISTRY_V08.json` (ids below)
- teacher messages `g#N`, read through `HoldoutGuard`

## A. Before the session (all from data closed before the session date)
| # | Rule | Class | Source |
|---|---|---|---|
| A1 | Two timeframes. Daily and weekly say *where* buying is valid; 15m (5m for reading) says *when*, the stop, the target and the size. | U | lesson 1 |
| A2 | **Universe:** U3, 150 speculative US stocks chosen on Apr–Jun 2026 data only (rule in `scripts/screen_universe_r3.py`). Plus the day's top-5 gainers at 10:00 ET from the same U3, chosen with data closed by 10:00. | E (U3), T (top gainers `g#2121`, `g#5464`) | |
| A3 | Scan all of U3 with `practice/forward_scan.py` (trend, nearest prior low and high, room). The scan only sorts; I choose from the charts. | E | |
| A4 | **Watchlist:** at most 8 names. Each has a named buyer zone from the registry: `zone.uptrend`, `zone.prior_low`, `zone.opposite`, `zone.broken_high`, `zone.fib`, `volume.range`, `candle.prominent_buy` or `zone.current`. Each has its nearest seller zone, an entry scenario (which pattern, at what level), a rejection condition, an invalidation level and my expectation. The names are listed as `1. SYM ...` under the plan's `## Watchlist` heading; the harness reads the watchlist from there and nowhere else. | T (zones), I (the cap of 8), E (the format) | lesson 1–2 |
| A5 | **Uptrend (zone 1) is preferred.** A downtrend name is allowed only when the pattern itself is تحقق الإيجابية or انتفاء السلبية at a buyer zone. | T | `zone.downtrend`, lesson 1 |
| A6 | Exclude event-driven names whose price is pinned by a deal (merger arbitrage). | I | |
| A7 | The plan is hashed and the hash pushed to `docs/forward/PLAN_LEDGER.md` before 14:30 UTC (13:30 UTC in US summer time). | E | |

## B. Entry
| # | Rule | Class | Source |
|---|---|---|---|
| B1 | No entry without a completed bullish pattern, decided on the bar's **close**. Allowed triggers: `pattern.engulf_bull`, `pattern.failed_bear`, `pattern.false_break`, `pattern.inside`, `pattern.fakey`, `pattern.broken_buy`, `pattern.above_sell`, `pattern.pin`, `pattern.doji_bull`, `volume.above`. A breakout that is none of these is **not** a trigger. | T | `msg 44`; registry |
| B2 | The pattern must sit at the planned buyer zone, or at a 15m buyer zone that forms inside the daily context (`zone.current`). | T | lesson 1 |
| B3 | Golden rule: either تحقق الإيجابية or انتفاء السلبية is complete, by a close. | U | `msg 26`, `msg 44` |
| B4 | 15m close above its 200-bar average. | T | `g#25237` |
| B5 | First tradable bar: the one ending 10:00 ET. The 09:30 bar is read, never traded. | E (v2 skip-open), T (screen at 10:00) | |
| B6 | Entry mechanics: buy at the next 15m open after the confirming close, with the PTDP report frozen at that close. One order, no batches, no standing orders (a standing order would need its report written before the trigger closes). | T (entry on completion, `method.entry`), E (no batches: account too small; no standing orders) | |
| B7 | No new entry after the 15:00 ET bar closes. | E | |
| B8 | **Room:** the first target (nearest daily or 15m seller) must be at least 2R from entry, or there is no trade. | T | `g#4222`, lesson 1 zone-1 caution, `g#4353` |
| B9 | On a gapped top gainer, no entry after the opening 15m candle has given back more than half its range. | I (I-a) | dev lessons |
| B10 | No entry on a news shock (gap > 20 % on volume far above normal). | I (I-f) | |

## C. Stop and size
| # | Rule | Class | Source |
|---|---|---|---|
| C1 | Stop = lowest point between the pattern reference and the confirming close. | T | `method.stop`, `msg 43–44` |
| C2 | The stop is activated by a **15m close** below it; exit at the next 15m open. Execution at the stop price is not guaranteed. | T | `g#25823`, `g#25826`, `g#4218` |
| C3 | Stop distance from entry ≤ 3 %, with the fill margin allowed for. If the only structural stop is wider, pass; never a micro-stop inside noise. | M (3 %), I (I-b) | `msg 43 @2:00` |
| C4 | Risk ≤ 1 % of equity including costs, sized by the PTDP gate (`size_for_risk`). Fractional shares allowed. | owner rule, E (fractional) | RISK_POLICY |
| C5 | At most 3 open positions, and at most 3 % of equity at risk in total. | E | |
| C6 | Overnight gap below the stop: the stop stays close-based. If the 09:30 bar closes below the stop, the exit is at the next open (09:45). Nothing exits on a close that has not happened yet. The loss can exceed 1R and is recorded as such. | T (C2), E (the gap handling) | |

## D. Management and exit (every completed 15m bar of a position is decided)
| # | Rule | Class | Source |
|---|---|---|---|
| D1 | Target hit intrabar: exit at the target, or at the open if price gaps through it. | T (target), E (fill model) | |
| D2 | **Bearish engulfing at the highs:** exit at the next open. Mechanical definition: a red 15m bar whose body covers the previous green bar's body, with the higher of the two bars' highs ≥ 99.8 % of the highest high since entry. | T (rule `g#25127`), E (the 99.8 % definition) | |
| D3 | 15m close below stop: exit at the next open. | T | C2 |
| D7 | D1–D4 are applied by the harness, not by me, so an exit cannot be skipped. A discretionary exit outside D1–D4 is allowed only as a recorded deviation. | E | mandate point 6 |
| D4 | Time limit: exit at the close of the 3rd session after entry. | E | `g#10822` is Mod, not AA |
| D5 | No stop moves, no partial exits in v1. | E | keeps v1 testable |
| D6 | A position carried overnight is evaluated bar by bar the next session, from its first bar. | owner rule | mandate point 6 |

## E. Portfolio
- SAR 1,000 virtual capital = **USD 266.67** at the fixed peg of 3.75 SAR per USD (E).
- A **5 % drawdown from peak equity** (marked at closes) halts new entries. The evaluation track then ends (owner rule).
- Costs: see [FORWARD_PROTOCOL](FORWARD_PROTOCOL.md) § Costs.

## F. What is not in v1 (known gaps, not invented)
- Market-quality filter (`g#3872` is a Saudi number).
- Batches (`method.entry`).
- Trailing stops.
- Short selling: the teacher allows it outside Saudi, but v1 stays long-only (E).
- The weekly 10 % and 1h 3 % thresholds, which are unverified.
