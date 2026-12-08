---
tags: [tradinglab, research, volume, zones, specification]
date: 2026-12-08
status: SPECIFICATION ONLY, awaiting owner approval; nothing run, downloaded or queried; $0.00; V1 and V2-01 frozen
---
# Volume candles and zone location: research specification (`D-130`)

## Bottom line
- The teacher uses the volume candle in **all five roles** asked about, but never as a signal by itself. What counts is **where it formed and which side price then closed on**.
- The teacher gives **no number**. They compare the bar with earlier bars **by eye**. Every threshold below is mine and is marked as engineering.
- The cleanest first test: **does a close above a volume candle behave differently from a close above a similar ordinary candle?** Then: does location add to it?
- Fresh data: US shares from **2021 to November 2025**, before anything held locally. Expected data cost $0 from the provider already used, **unverified** because no query was made.
- **Approval is needed for:** the definitions in §4, the data download, and the run. None of the three is implied by approving another.

## ملخص بالعربية
- شمعة الكميات عند الأستاذ: منطقة مشتري أو بائع، وتأكيد دخول بالإغلاق أعلاها، ودليل معاكس بالإغلاق أدناها، ودعم ضمن «النظرة الشمولية»، ووسيلة رصد.
- لا تكفي وحدها: المهم موقعها (مقابل دعم أو مقاومة) وهل تم الإغلاق أعلاها أو أدناها.
- لم يحدد الأستاذ رقماً للكميات العالية، ويقارنها بالنظر بما قبلها. أي رقم في هذه الوثيقة اختيار هندسي وليس من كلامه.
- لا يبدأ أي اختبار ولا تحميل بيانات إلا بموافقتك.

## 1. What the teacher says
`L1`-`L5` = the lesson transcript. `g#N` = their own message in the course group, read through the holdout guard. Quotes are short fragments.

### 1.1 Definition
| Statement | Source |
|---|---|
| Volume is the shares traded on the chosen timeframe | L4 |
| Five bar sizes; only **high** and **very high** matter, and one "high" class would be enough | L4 |
| Compare with **earlier** bars only. Some use 10 or 20 earlier bars; they judge by eye («أقارنه بالنظر فقط») | L4 |
| The colour of the volume bar does not matter | L4 |
| Change percentage does not matter for a volume candle | `g#449` |
| Auction and private-deal volume are ignored («لا أتخذ عليها أي قرار») | `g#1942`, `g#9441`, `g#25123` |
| The range is drawn from its high to its low; positive by a close above and while the low holds | `g#1264` |
| With a gap, the edge is taken from the previous close | L1, `g#939`, `g#2350`, `g#4214` |
| Gap up on good news with high volume: use the lower edge of the body; a close below it is an exit | L2, `g#3221`, `g#5865` |
| Long gap down on bad news with high volume: use the top of the body; the gap is a target | L3 discussion, `g#4767`, `g#7486` |
| A formula for colouring volume candles was mentioned and left for later; none was given | `g#2561` |

### 1.2 Position and location
| Statement | Source |
|---|---|
| Four positions: after a rise not closed above and low lost (selling); after a rise closed above (buyer still stronger); after a fall closed above (a favourite pattern); after a fall not closed above (seller still strong) | L4 |
| These candles do not form at random; they form against **support or resistance**. Knowing which is the key to using volume | L4, `g#3065`, `g#4296` |
| Resistance causes: top of a selling candle, top of a volume candle, low of a broken volume candle, top of a broken buying candle, prior top | L4 |
| Support causes: low of a weekly volume candle, a bottom on a larger timeframe | L4 |
| Price above a larger-timeframe volume candle means buyers prevail; inside it, its low is support and its high resistance | L4, `g#3108` |
| A close above or below must be checked against the larger-timeframe zone | `g#2411` |
| The same background applies to all four positive candles, not only volume | L4, `g#3768` |

### 1.3 The roles
| Role | Used? | Evidence | Condition or limit |
|---|---|---|---|
| Buyer zone | **Yes**, twice: the close above it, and the return to it after a rise | L1, `g#783`, `g#1006` | Preferably formed after a fall (L1) |
| Seller zone | **Yes**: a broken one when price returns; its top while not closed above | L2, `g#2025`, `g#5865` | |
| Entry confirmation | **Yes**: the close above completes a bullish pattern | L1, `g#4298`, `g#25222` | If the stop is far it is **not** a pattern, only positivity, and another pattern is sought (`g#4290`, L4: over 5%) |
| Supporting evidence | **Yes**: one more reason at the same place («النظرة الشمولية») | L3 discussion, `g#755` | Not needed for an engulfing candle (`g#1264`) |
| Contradictory evidence | **Yes**: close below after a rise is an exit; a long upper wick on volume calls for caution | L2, `g#2411`, `g#4033`, `g#1167`, `g#6658` | Negative divergence checked at resistance (`g#3022`, `g#3980`) |
| Surveillance | **Yes**, lighter evidence: alerts set above a high bar "to watch only" | `g#4828`, `g#5684`, `g#25549` | Not an entry |
| Trailing stop | Also used: stop raised to the low of the latest volume candle | `g#21974`, `g#21976` | |

### 1.4 What is not the teacher's
| Item | Whose |
|---|---|
| Volume bar crossing its own average, green candle required, then close above | Community (`g#10561`, `Mod`) |
| Volume above its average at support | Community (`g#10880`) |
| "Highest of the previous 10 or 20 candles" as the test | **Engineering.** The teacher mentions that others use 10 or 20 |
| Any multiplier, percentile, 3% rise-away, swing width, zone age, matching rule, horizon | **Engineering** |
| Practice engine requiring a non-green candle for "close above volume" | **Engineering**, and not supported by the sources above |

## 2. Existing implementation (reuse, no new architecture)
| Piece | Where | Does | Gap for this study |
|---|---|---|---|
| Volume test | `practice/engine.py::is_volume_candle` | Higher than all previous N (10 daily, 20 on 15m); can skip first and last candle | No gap rule, no time-of-day view |
| Volume origins and close history | `core/perception.py::candidate_areas` | Previous 10; first close above and below | Describes only |
| Volume ratio | `runtime/reasoning.py::volume_evidence` | Ratio to median of 20, no threshold | A third definition; not used here |
| Buyer and seller zones | `practice/engine.py::buyer_zones`, `seller_zones` | Prior low and high, broken high and low, buying and selling candles, volume zones, Fibonacci | Not independently checked |
| Bar cleaning and 60m building | `core/deterministic_engine.py` | Regular-session, closed candles | None |
| Daily trend state | `core/structural_trend.py` | Used only as a matching variable | None |
| Cost settings and price path | `core/v2_outcomes.py` | Standard library, three cost settings | Not needed for the event study itself |
| Partitions, seals, hashes | `scripts/historical_dataset.py`, `scripts/v2_experiment.py` | Pattern to copy | New manifest |
| Download and universe screen | `scripts/acquire_alpaca_sip.py`, `scripts/screen_universe_r3.py` | Provider used before | Needs date-based screen, delisted names, compressed storage |

V1 reads no volume and is not touched. New code would be one event module and one runner, with synthetic tests.

## 3. Research questions
Three primary hypotheses, fixed now. Everything else is descriptive and cannot support a claim.

| ID | Question | Frame |
|---|---|---|
| **H1** | After a close above a volume candle, is the later movement different from after a close above a matched ordinary candle? | 15m |
| **H2** | Is that difference larger when the candle formed at a higher-timeframe buyer zone? (interaction) | 15m with daily zones |
| **H3** | When price returns to a daily volume-candle zone after a rise, is the later movement different from a return to a matched ordinary candle zone? | daily |
| secondary | Mirror of H1 and H2 for a close **below** a volume candle after a rise, at seller zones | 15m |
| descriptive | Volume candle at its own close, with no confirmation (the teacher does not treat it as a signal) | 15m, daily |

### The five groups
| Group | Reference candle |
|---|---|
| A. Baseline | Every eligible candle, by time of day |
| B. Volume alone | Volume candle, away from any zone |
| C. Location alone | Ordinary candle at a zone |
| D. Volume and location | Volume candle at a zone |
| E. Matched controls | Ordinary candle, away from zones, matched to B, C and D |

H1 compares B with E and D with C, so each comparison has the same zone status. H2 is (D − C) − (B − E).

## 4. Definitions to approve (all engineering unless sourced)
| Item | Primary | Reported alongside |
|---|---|---|
| Volume candle, 15m | Volume above **every** one of the previous 20 eligible candles | previous 10 |
| Volume candle, daily | Above every one of the previous 10 days | previous 20 |
| "Very high" | No second threshold | percentile rank, shown only |
| Time-of-day view | Volume above the same time slot in every one of the previous 20 sessions (no multiplier) | table of the two flags crossed |
| Auction candles | First and last 15m candle of the session are neither events nor comparisons | included |
| Range | Low to high, extended to the previous close when the candle's range does not contain it (source: gap rule) | without extension |
| News gaps | Not applied: no size for a "long" gap exists | days with an opening gap in the stock's largest 5% flagged, using earlier days only |
| Confirmation | First close above the high within 26 candles, before any close below the low (wicks allowed) | time taken |
| Repeats | One event per confirming candle, using the latest reference | |
| Buyer zones (non-volume) | Daily prior low, broken high, buying candle of 3% or more, breached selling candle; swing width 3; up to 120 days; gone after a daily close below | width 1; each type separately |
| Seller zones (non-volume) | Daily prior high, broken low, selling candle | |
| "At a zone" | The reference candle's range overlaps a zone known before that session | weekly zones |
| Volume-candle zones | Kept out of "location" so the two factors stay separate; studied in H3 | |
| After a rise or fall | Close compared with 20 candles earlier (15m) or 10 days earlier (daily) | the other value |

**Outcome-blind check before any result.** Count how often each flag occurs. If "at a zone" holds for more than half of candles or under 2%, or a group has under 500 events, stop and bring a revised definition to you. Definitions may change only on counts, never on price outcomes.

## 5. Procedure and controls
1. Approve §4. Write synthetic tests, including "adding later candles changes nothing earlier".
2. Download the development period only. Run integrity checks.
3. Counts only. Freeze code, definitions and data hashes in a commit.
4. Run the event study once on development. Report all pre-registered results, including null ones.
5. Only if a hypothesis passes: download validation, run once unchanged. Qualification stays undownloaded until then.

**Causality.** Zones use daily candles closed before the session; swings count only after their confirming candles; the universe uses the previous quarter; matching uses only what was known at the event; measurement starts at the **next candle's open**.

**Matching.** Exact on stock, calendar quarter, time-of-day slot, and direction of the reference candle's change. Within bands (thirds) of: reference range relative to the stock's usual range, SPY move from the open, stock's prior 14-day volatility, daily trend state. Up to five controls per event. If none match, relax in this order: trend state, volatility, market move. Unmatched events are counted and shown.

Volume candles tend to be large, so **candle size is the main confounder**; the size match is not relaxed. Not controlled: news and earnings (no point-in-time calendar), off-exchange and block prints inside US volume.

## 6. Measures and criteria
Horizons, fixed now. 15m events: 1, **4 (primary)**, 8 candles, session close, third session close. Daily events: 1, 3, **5 (primary)**, 10 sessions. Events too late in a session for 4 candles are counted and left out of the primary measure.

| Measure | Definition |
|---|---|
| **Primary** | Return from next open to horizon close, minus SPY over the same time, divided by the stock's prior 14-day average true range |
| Excursion | Largest favourable and adverse move within the horizon, same unit |
| Continuation and reversal | Share ending in the event's direction; which comes first, +1 or −1 usual 15m range; share closing back through the reference candle |
| Distribution | Median, quartiles, 5th and 95th percentiles, share beyond ±1 unit |
| Incremental contribution | Matched difference (event minus controls); H2 difference of differences |
| Across stocks and sessions | Difference per stock and per quarter; share of stocks with the same sign; result without the best 5% of sessions |
| Uncertainty | 95% ranges by resampling whole sessions; resampling stocks as a check; Holm correction over H1 to H3 |
| Costs | Differences in percent shown beside round-trip costs of 0.04%, 0.40% and 0.80%. No trades are simulated |
| Stop width | Share of events with the structural stop within 3% and within 5% (the teacher's two figures) |

A favourable movement is **not** a profit: it ignores fills, stops, order of highs and lows inside a candle, capital and costs.

**Passing development** requires all of: corrected 95% range excludes zero; same sign for at least 60% of stocks with 10 or more events; same sign in both development years; still same sign without the best 5% of sessions. **Passing validation:** same sign and a 95% range excluding zero. Anything else is reported as not supported. A passing difference smaller than the costs is "predictive but not shown tradable". No result promotes a strategy.

**Size needed (rough).** To detect a difference of 0.1 standard deviation with three corrected tests needs about 2,100 independent events per group; sessions move together, so two to three times that. If a volume candle occurs about 1 time in 21 (what pure chance would give for "above the previous 20"), development holds tens of thousands. Measured in step 3.

## 7. Fresh data plan (not authorized)
| Item | Proposal |
|---|---|
| Market | US common shares on NYSE, Nasdaq and AMEX, plus SPY |
| Universe | The round 3 rule (price at least $5, median daily traded value at least $20M, ranked by median daily move, top 150), re-run **each quarter using only the previous quarter**, including since-delisted names |
| Development | 2022-01-03 to 2023-12-29 |
| Validation | 2024-01-02 to 2024-12-31 |
| Qualification | 2025-01-02 to 2025-11-28, run once |
| Warm-up | Daily candles from 2021-01-01; 20 earlier sessions of intraday |
| Timeframes and fields | 5-minute (15m and 60m built from it) and daily: open, high, low, close, volume, trade count, volume-weighted price. Split-adjusted for study, unadjusted prices for the $5 screen |
| Provider | Alpaca consolidated (SIP) history, as used before |
| Availability | A previous pull worked without a subscription (`docs/practice/ROUND3_PROTOCOL.md`). History depth, delisted coverage, rate limits and terms today are **UNVERIFIED** |
| Cost | **$0 expected**, unverified. If a charge appears, stop |
| Credentials | Your existing key, used only after you authorize |

**Exposure and overlap.** The earliest candle held locally is 2025-12-01, so no new stock-day repeats one already used; the download script must refuse any later date. Sealed and frozen sets are not opened. Same companies may appear in earlier years: results are also shown without previously examined symbols. Honest limit: my parameter choices come from work on 2026 data.

**Integrity checks.** File hashes; exchange calendar completeness including half days; no duplicate or invalid candles; stock-days with missing candles excluded and counted; intraday volume reconciled with daily volume; split jumps checked; reused ticker symbols detected by long breaks.

## 8. Computing requirements (estimates, not measured)
| Item | Estimate |
|---|---|
| Stock-sessions | about 150,000 over four years |
| Download | a few thousand requests, under two hours |
| Storage | about 250 MB compressed for all periods, about 120 MB for development. The current JSON layout would need several GB |
| **Disk** | The Mac has only about **2.5 GB free**. Compressed storage fits; freeing space first is safer |
| Run time | under an hour per period on this Mac, standard Python |
| Model calls and spend | none, $0 |

## 9. Disclosure accounting (frozen 23-case set)
`EV-18`, `EV-19` and `EV-22` stay unchanged and flagged. Some cases also carry the earlier market-day overlap mark. Any future assessment reports: all 23 cases; and the set without the **union** of both groups, each case removed once, with the reason or reasons listed. The rule is in `registries/evalset_v1_exposure_flags.json`. Which cases carry the day mark is part of the case key and is kept private.

## 10. Remaining uncertainties
1. What "high" means: the teacher judges by eye, so code may mark candles they would not.
2. **Fidelity cannot be checked numerically.** Their examples are mostly Saudi shares and no Saudi price data is held. This corrects Stage 1 of the `D-129` roadmap.
3. Whether Saudi practice carries to US shares; they say their US experience is none (`g#4222`).
4. "After a fall preferred" and "stronger after a rise or sideways" both appear in L1.
5. Whether the low breaking by a wick spoils a later close above.
6. Which volume candle matters when several overlap, and when a zone is spent.
7. News gaps have special edges but no size definition.
8. US volume includes off-exchange and block trades that bars cannot separate.
9. Coded zones may still be too broad to mean "location"; the count check in §4 is the guard.

## 11. Decisions needed from you
1. Approve or change the definitions in §4 and the three hypotheses.
2. Authorize the development-period download (2021 warm-up to 2023) with your Alpaca key.
3. Authorize the counts step, then separately the event study.
