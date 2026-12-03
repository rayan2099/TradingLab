# Method taxonomy: what is universal, what is the teacher's, what is ours (round 3, 2026-12-03)

The owner asked for every element of the trading method to be put in one of five categories and checked against the original teacher materials. This note does that.

**Sources checked this session**
- The lesson 1–5 transcript (owner-supplied, project library).
- The rules document [`CANDLES_VOLUME_RULES.md`](../CANDLES_VOLUME_RULES.md) (CVR).
- The teacher's own messages in the practice group «احتراف المضاربات اللحظية ٩» (`g#N`). They were read through `runtime/holdout_guard.py`, so held-out examination material was not opened.
- The round 2 study of his X and Telegram chart posts.

Group messages are quoted only in short phrases.

## Who said it
The CVR mixes three voices. Only the first one counts as "the teacher".

| Code | Voice | Where |
|---|---|---|
| **AA** | Ahmed Abu Abdullah himself | lessons `msg 7, 26, 43, 44`; his own group posts |
| **CB** | Course B (Abu Madeleine): zone drawing and grading | `msg 94–100`, CVR §2.3–2.5 |
| **Mod** | The group's most active member, not the teacher | CVR §8.2 onward |

## The five categories
| Cat. | Meaning |
|---|---|
| **U** | **Universal principle.** The teacher states it as general market logic, and nothing in it depends on Tadawul. |
| **T** | **Explicit teacher rule.** AA states it as a rule, with no number tied to one market. |
| **M** | **Market-specific numerical parameter.** A number set on Saudi stocks. Its *meaning* may carry over to another market; the number may not. |
| **E** | **TradingLab engineering assumption.** Introduced to make the method computable. Not from AA. |
| **I** | **My discretionary interpretation.** My own reading, to be tested, never cited as the method. |

## Verified: AA says the method is not tied to one market
- He says candles and volume are valid for all markets and all timeframes: «صالحة لكل الأسواق ولكل الفواصل» (`g#25223`, also `g#4215`).
  - His example was a US stock on 5m, entered on a close above a volume candle (`g#25221–25222`).
  - He also applied it to Bitcoin on the 1-minute chart (`g#4353`).
  - He calls crypto "fertile ground" for practice (`g#3390`, `g#3773`).
- Lesson 1 says the Saudi market allows only buying, «بينما الأسواق الأخرى نبحث عن نموذج داعم للهبوط». So in other markets the same method is used for sell trades too. **Long-only is therefore a market constraint, not part of the method.**
- **Caveat.** This is his claim, not tested evidence. He also says his US experience is «صفر» (`g#4222`). The US evidence is one anecdote (+141 %) and his students' reports (`g#5669`). The claim is verified as *his position*, not as a fact about edge.

## Classification

### Premise and structure
| Element | Cat. | Who | Source | Note |
|---|---|---|---|---|
| Market makers trade in size, so they cannot hide their footprints; our job is to find and follow them | **U** | AA | lesson 1 (`msg 7` intro) | The core premise |
| «الفوليوم مفتاح الحقيقة»: volume is the key to truth | **U** | AA | lesson 1; `g#25552` | |
| Two timeframes: the higher one says *where* buying is valid, the lower one gives entry, stop, target and risk size | **U** | AA | lesson 1 (`msg 7 @5:00`) | |
| Higher timeframe read two ways: the opposite zone (price returns to an old buyer) and the current zone (positivity forms where price is now) | **T** | AA | lesson 1 | |
| No entry without a bullish intraday pattern: «لا دخول إلا بنموذج لحظي داعم للصعود» | **T** | AA | `msg 44` | Same-timeframe zones give a view, not an entry |
| Every bullish signal is positivity achieved or negativity cancelled (and the mirror for sellers) | **U** | AA | `msg 26`, `msg 44` | Memorise note 2 |
| «النظرة الشمولية»: the more bullish reasons at the same place, the stronger the case | **U** | AA | `msg 44` note 3; `g#25237` ("more than one strategy on the same case") | It means *different* reasons at one price, not many overlapping zones |
| Trade quality comes from management, not the pattern | **U** | AA | lesson 1 | |
| If you can't watch full-time, raise the timeframe (1h instead of 5m/15m) | **T** | AA | lesson 1 | |
| Keep it simple: avoid indicator overload | **T** | AA | lesson 1; `g#24328` (he uses none) | |
| Long only | **M** | AA | lesson 1 | A Tadawul constraint. Our simulation stays long-only by **E** choice. |

### Zones (higher timeframe)
| Element | Cat. | Who | Source | Note |
|---|---|---|---|---|
| The 7 buyer zones: uptrend, previous low, volume candle, buying candle, broken high, broken selling candle (انتفاء السلبية), Fib 50/61.8 | **T** | AA | lesson 1, CVR §2.1a | The **uptrend is zone 1, "the backbone"**. The engine has no uptrend zone (see the diagnosis). |
| Caution in an uptrend when price faces a previous resistance, a big moving average or a supply zone | **T** | AA | lesson 1 zone 1; `g#4222` | `g#4222` is the one thing he insists on for the US: a bullish pattern, and price *not* facing prior resistance |
| The 7 seller zones and «انتفاء الإيجابية» | **T** | AA | lesson 2, CVR §2.2a | |
| Buying-candle zone runs from low to **close** | **T** | AA | lesson 1 zone 4 | |
| Zone drawing per base candle; grading rules: fresh, a full candle exits, a move of ≥ 2× the zone height, < 6 candles inside | **T(CB)** | CB | `msg 96–98` | Course B, not AA. Not used by the engine. |
| Daily zones broken → use weekly ones; a demand zone counts only after its move broke a prior top | **T(CB)** | CB | `msg 100` | Course B |
| "Price rose away from the zone" = close ≥ 3 % above it | **E** | TL | `engine.PARAMS.rise_away_pct` | |
| Swing confirmation k = 3 daily / 2 on 15m; zone history 120 days; Fib minimum move 8 % | **E** | TL | `engine.PARAMS` | |
| Zone "contact" = within the last 8 15m bars | **E** | TL | `engine.PARAMS.contact_lookback_bars` | |

### Candles and patterns (lower timeframe)
| Element | Cat. | Who | Source | Note |
|---|---|---|---|---|
| Change % is close-to-close (previous close to this close) | **T** | AA | `msg 43 @9:35` | Gap-up selling candle: measured open → close (lesson 2) |
| The 4 positive / 4 negative candles | **T** | AA | lessons 1–2 | |
| The meaning of a buying candle: only a strong buyer can move price that much in that bar | **U** | AA | lesson 3: a 15m stock cannot rise 3 % «إلا من خلال مشتري قوي» | This meaning is what must carry over |
| 15m buying/selling candle ≥ 1 % | **M** | AA | lesson 3 (the 1 % quote) | See "thresholds" below |
| Daily (and 15m zone candle) ≥ 3 % | **M** | AA | lessons 2–3 | |
| 1h ≥ 3 %, weekly ≥ 10 % | **M, unverified** | (AA?) | CVR cites `msg 10` | **Not found** in lessons 1–5 or the group. The `msg 10` text is not available locally. |
| "Don't be too strict": a −0.96 % candle accepted | **T** | AA | `msg 44` | Engine tolerance 0.95 % is **E** |
| Volume candle = higher than the previous bars | **T** | AA | lesson 1 | "Highest of the prior 10 (daily) / 20 (15m)" is **E** |
| Ignore the closing-auction bar | **T** | AA | lesson 3 «شموع المزاد»; `g#25123` | Excluding the US *opening* print too is **E** |
| The 12 patterns: engulfing as a single decision with its line at the close; inside bar (number of inside candles irrelevant); fakey (the next candle must stay inside the mother); pin bar (colour irrelevant); broken buying candle then close above; failed bearish engulfing; others | **T** | AA | `msg 43`, `msg 44` | |
| Positive divergence = supporting evidence only (للاستئناس) | **T** | AA | `msg 43 @34:20`; `g#24328` | |
| Pattern window 10 or 26 bars; skip the opening bar; stop ≥ 1× ATR | **E** | TL | `engine.PARAMS`, v2 | v2's fixes came from Period A, not from AA |

### Risk, entry, exit
| Element | Cat. | Who | Source | Note |
|---|---|---|---|---|
| Stop distance must not exceed 3 % | **M** | AA | `msg 43 @2:00` | The principle, a bounded known risk before entry, is **U** |
| Stop at the lowest point between the pattern line and the close above it | **T** | AA | `msg 43–44` | |
| **Stop triggers on a *close* below the low of the candle that broke the level, not on a touch** | **T** | AA | `g#25823`, `g#25826`, `g#4218` | **The engine stops on an intrabar touch.** Implementation gap. |
| Target = 2–3× the stop, or the next seller zone | **T** | AA | `g#4353`, CVR §5 | Fixed 2R is an **E** choice inside his range |
| Entry: on completion, on a retest, or in batches; trader's choice; batches preferred | **T** | AA | `msg 44`; `g#24328` | The engine buys everything at the next open (**E**) |
| Exit on a bearish engulfing at the highs, on its close | **T** | AA | `g#25127` | Not in the engine |
| Trailing the stop under new positive candles on 5m | **T(group)** | AA/Mod | CVR §8 | Not in the engine |
| 3-session time stop | **Mod** | Mod | `g#10822` ("my way") | Not AA. The engine's 10 sessions and round 2's 3 are **E**. |
| Measure stop % from the pattern line down; target from the line up | **T** | AA | `msg 44` | |

### Universe and market context (the part the engine left out)
| Element | Cat. | Who | Source | Note |
|---|---|---|---|---|
| **Focus on speculative stocks with momentum now** | **T** | AA | `g#24328` | The 22 US mega-caps are close to the opposite |
| **The stock should be speculative and above the 200 MA on 15m** | **T** | AA | `g#25237` | Not in the engine |
| **Work from the top-gainers list** (الأكثر ارتفاعا): find the pattern that put the stock there; scan it on 5m | **T** | AA | `g#461`, `g#2121`, `g#3405`, `g#5464`, `g#6940` | His daily homework and live workflow |
| **Test a strategy by whether it caught most of the day's top gainers** | **T** | AA | `g#21784` | A fidelity test we can run |
| Market quality supports the trade | **U** | AA | `g#24328` | |
| Market is "good" if first-hour traded value is above SAR 1 billion and above prior days | **M** | AA | `g#3872` | The principle, turnover compared with recent days, is **U** |
| Avoid distractions 10:00–15:00 | **M** | AA | lesson 1 | Saudi session hours |
| Wait before results season | **T** | AA | round 2 study | |

## The thresholds question
- **His answer.** Asked whether US intraday change percentages are the same as for TASI (`g#3396`), he said he has not traded the US, but his students use the same percentages (`g#3397`). So "1 % / 3 % unchanged" is his answer, given second-hand.
- **What `g#4222` is about.** Its «المدى النسبي لا يهم» answers a different question: which size of daily gain to pick among US top gainers (`g#4221`). It is not about candle thresholds.
- **Why the meaning may not carry over.** The meaning he gives a 3 % candle is "only a strong buyer could do this". On our 22 stocks the same 3 % daily candle happened on:
  - 2 % of days for KO, PG and COST;
  - 47–50 % of days for AMD and INTC (cross-checked against the 15m session closes).

  A fixed percentage therefore means "strong buyer" in one stock and "an ordinary day" in another. The stocks he trades, and his US students trade (top gainers such as RGC, `g#4019`), are speculative names where 1 %/15m is meaningful.
- **Classification.** The fixed numbers are **M**, with his blessing as a default. Scaling them to each stock's own volatility is **I** (my hypothesis, not his rule). Choosing a universe where his numbers keep their meaning is closer to **T**, because he asks for speculative momentum stocks.

## My interpretations so far (category I, never to be cited as the method)
- **"No room under the seller":** declining when a seller zone sits within about 2R. Partly supported by `g#4222` and lesson 1's uptrend caution. Round 1's 34 Period A trades inside seller zones did *better*. Unresolved.
- **A structural stop** (day low, base low) instead of the pattern micro-low (round 2, from his posts). Consistent with his close-based stop and «مجازفي» for tight stops, but the exact choice is mine.
- **One or two meaningful lines per chart** (round 2).
- **Volatility-scaled thresholds** (above).
