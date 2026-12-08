---
tags: [tradinglab, trend, sensitivity, development-data]
date: 2026-12-08
status: analysis only; no V1 rule changed
---
# Structural trend sensitivity (development data only)

Reproduce: `python scripts/trend_sensitivity.py <scratch_dir>`. 34 gap-free development symbols, 782 midday samples,
334 completed 15m bullish fakey closes. The sealed evaluation session was not read. At k=1 the script matches the
active classifier on every sample (0 mismatches).

**What varies:** pivot width k (1, 2, 3 candles each side, known only after the k-th later candle closes) and how the
two frames combine: `strict` (daily and 60m both up or corrective, the current V1), `60m not down` (daily up or
corrective, 60m anything except established down), `daily only` (60m is information). Zones, pattern, stop and seller
gates are the unchanged engine (their own pivots stay at k=1).

## 1. Classification distribution (782 midday samples)
| Frame | k | Down | Undetermined | Up | Corrective | Insufficient |
|---|---|---|---|---|---|---|
| daily | 1 | 303 | 351 | 70 | 58 | 0 |
| daily | 2 | 372 | 287 | 64 | 59 | 0 |
| daily | 3 | 454 | 237 | 47 | 37 | 7 |
| 60m | 1 | 211 | 398 | 87 | 86 | 0 |
| 60m | 2 | 236 | 384 | 113 | 49 | 0 |
| 60m | 3 | 299 | 323 | 100 | 60 | 0 |

## 2. Eligibility
| Passes the trend rule | k=1 | k=2 | k=3 |
|---|---|---|---|
| midday: daily frame alone | 128 | 123 | 84 |
| midday: 60m frame alone | 173 | 162 | 160 |
| midday: strict (current V1) | **24 (3.1%)** | 31 | 21 |
| midday: 60m not down | 81 | 89 | 56 |
| midday: daily only | 128 | 123 | 84 |
| fakey closes: strict | 12 | 13 | 9 |
| fakey closes: 60m not down | 34 | 28 | 25 |
| fakey closes: daily only | 46 | 51 | 38 |

## 3. Pivot stability and discovery delay
| Frame, k | Pivots per 100 bars | Broken within 5 bars | Within 20 | State changes per 100 closes | Delay (bars) | Median move before confirmation |
|---|---|---|---|---|---|---|
| daily 1 | 45.0 | 50.8% | 72.4% | 28.7 | 1 | 7.17% |
| daily 2 | 27.1 | 40.2% | 64.5% | 16.1 | 2 | 9.58% |
| daily 3 | 17.4 | 35.8% | 58.3% | 10.5 | 3 | 11.59% |
| 60m 1 | 47.7 | 52.6% | 75.1% | 27.6 | 1 | 1.92% |
| 60m 2 | 28.5 | 45.8% | 67.7% | 17.6 | 2 | 2.83% |
| 60m 3 | 20.9 | 40.3% | 63.2% | 13.3 | 3 | 3.57% |

A larger k gives steadier swing points and confirms them later, after price has already moved further.

## 4. Why opportunities are excluded
**The trend rule and the other gates are two filters of similar severity.** Of 334 fakey closes, strict trend
alignment at k=1 passes 12 on its own, the non-trend gates together pass **16** on their own (12 symbols, 15
symbol-days; 6 engine-qualified), and **no close passes both**. No trend setting can keep more than those 16.
Within the non-trend gates (one close can fail several):

| Gate | Closes |
|---|---|
| Seller zone nearer than 2R (engineering policy, not the teacher) | 242 |
| Entry inside a seller zone | 146 |
| Seller zone inside the buyer zone | 142 |
| No retested broken-high buyer zone | 127 |
| Execution stop > 3% | 32 |
| Pattern stop > 3% | 21 |
| Close below the zone / width abstain | 4 / 1 |

Trend states (daily/60m) of the 16 opportunities each configuration rejects:

| k | Rule | Rejected | daily/60m state and count |
|---|---|---|---|
| 1 | strict | 16 | undet/undet 5, undet/down 4, down/undet 4, down/up 1, corr/down 1, corr/undet 1 |
| 1 | 60m not down | 15 | undet/undet 5, undet/down 4, down/undet 4, down/up 1, corr/down 1 |
| 1 | daily only | 14 | undet/undet 5, undet/down 4, down/undet 4, down/up 1 |
| 2 | strict | 16 | undet/down 4, down/undet 3, up/undet 2, undet/undet 2, down/down 2, up/down 1, corr/down 1, undet/corr 1 |
| 2 | 60m not down | 14 | undet/down 4, down/undet 3, undet/undet 2, down/down 2, up/down 1, corr/down 1, undet/corr 1 |
| 2 | daily only | 12 | undet/down 4, down/undet 3, undet/undet 2, down/down 2, undet/corr 1 |
| 3 | strict | 15 | undet/undet 4, down/down 3, down/undet 3, corr/undet 2, undet/down 2, corr/down 1 |
| 3 | 60m not down | 13 | undet/undet 4, down/down 3, down/undet 3, undet/down 2, corr/down 1 |
| 3 | daily only | 12 | undet/undet 4, down/down 3, down/undet 3, undet/down 2 |

## 5. Hypothetical outcomes (evidence is NOT sufficient to rank anything)
Fill at the next 15m open, **intrabar** stop at the pattern low (a simplification: not a close-based stop), 2R target,
3-session time exit, 0.15% fee and 0.05% slippage per side. Losses beyond -1R are gaps through the stop and costs.
Without any trend rule: 16 trades, 5 wins, mean -0.33R, range -4.31 to +3.33.

| Trades kept / wins / mean net R / engine-qualified kept (of 6) | k=1 | k=2 | k=3 |
|---|---|---|---|
| strict | 0 / – / – / 0 | 0 / – / – / 0 | 1 / 0 / -1.16 / 1 |
| 60m not down | 1 / 0 / -1.15 / 1 | 2 / 0 / -1.21 / 1 | 3 / 2 / +1.77 / 3 |
| daily only | 2 / 0 / -1.17 / 1 | 4 / 0 / -1.98 / 2 | 4 / 2 / +1.03 / 3 |

With 0 to 4 trades per cell these numbers say nothing about profitability. They are listed because they were asked for.

## 6. Agreement with the methodological evidence
| Point | What the teacher's material says (`CANDLES_VOLUME_RULES.md`) | Compared with V1 |
|---|---|---|
| Role of the trend | §2.1a: the uptrend is **one of seven** buyer zones ("the backbone"); a broken previous high is another | Requiring an uptrend **as well as** the zone is stricter than the source |
| Falling price | §3: the "opposite zone" is valid for buying while price falls into an old buyer zone | Same |
| Downtrend | §2.2a: "not always a sell"; a speculative bounce is possible | V1 blocks it (owner restriction) |
| Sideways | A close above a volume candle is stronger after a downtrend or range (§2.1a zone 3) | V1 blocks it (D-117, owner restriction) |
| Which frames | §3: a higher frame (daily/weekly) confirms the zone; 5m/15m gives the entry. One example uses 1h as the **lower** frame | A trend requirement on 60m has weak source support |
| Pivot width | not stated anywhere | k is an engineering choice |

No configuration here is teacher-certified. "Course B" lines about a daily uptrend are another teacher and carry no
authority.

**Correction:** earlier documents of mine credited the teacher with "a pullback in an uptrend is a re-buy; a rally in a
downtrend is a selling chance" (`g#25936, 26354, 26369`). The raw group export shows all three were written by the
group member "Mod". The line was also in the model-visible compact rules during run 01; it is removed now.

## 7. Recommendation
1. **Keep V1 unchanged for now.** There are no independent labels yet and no outcome evidence.
2. **When it is revisited, change the frame rule, not k.** Strict alignment stays between 21 and 31 of 782 for every k,
   while the daily frame alone passes 84 to 128. The candidate to test against independent labels is "daily up or
   corrective, 60m not established down", because it is closer to the source. It is not chosen for its trade count.
3. **Review the 2R clearance too.** It is an engineering policy with no teacher source, and it is the most frequent
   non-trend rejection (242 of 334). How many closes it blocks on its own was not measured.

## Correction (2026-12-08, `D-122`)
The 16 closes in §4 include 4 with a buyer zone wider than 8%, which the engine would abstain on once the trend block
is removed (it applies that check only when nothing else disqualifies). The non-trend gates pass **12** without them.
