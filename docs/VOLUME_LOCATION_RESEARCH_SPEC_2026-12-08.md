---
tags: [tradinglab, research, volume, zones, specification]
date: 2026-12-08
status: direction approved; definitions and hypotheses under owner review; availability checked, no bulk data; nothing run; $0.00; V1 and V2-01 frozen
---
# Volume candles and zone location: research specification (`D-130`, revised `D-131`)

## Bottom line
- The teacher uses the volume candle in **all five roles** asked about, but never as a signal by itself. What counts is **where it formed and which side price then closed on**.
- The teacher gives **no number**. They compare the bar with earlier bars **by eye**. Every threshold below is mine and is marked as engineering.
- The cleanest first test: **does a close above a volume candle behave differently from a close above a similar ordinary candle?** Then: does location add to it?
- Data: US shares **2021 to 2023** (conditionally authorized). Consolidated history is on the free plan. **Bulk download not started: too little free disk.** Survivorship is not solved by the provider's lists.
- **Still to approve:** the definitions and hypotheses in §3 and §4, and later the run.

## ملخص بالعربية
- شمعة الكميات عند الأستاذ: منطقة مشتري أو بائع، وتأكيد دخول بالإغلاق أعلاها، ودليل معاكس بالإغلاق أدناها، ودعم ضمن «النظرة الشمولية»، ووسيلة رصد.
- لا تكفي وحدها: المهم موقعها (مقابل دعم أو مقاومة) وهل تم الإغلاق أعلاها أو أدناها.
- لم يحدد الأستاذ رقماً للكميات العالية، ويقارنها بالنظر بما قبلها. أي رقم في هذه الوثيقة اختيار هندسي وليس من كلامه.
- لا يبدأ أي اختبار إلا بموافقتك. أما تحميل بيانات 2021-2023 فمأذون بشروط، ولم يبدأ لأن المساحة الفارغة أقل من 5 جيجابايت.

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

## 3. Research questions (revised `D-131`)
Three primary hypotheses. **T** = the idea comes from the teacher. **E** = my engineering. In all three the idea is T and the comparison is E. Everything else is descriptive and cannot support a claim.

| ID | Hypothesis tested (null: no difference) | Teacher's idea (T) | Frame |
|---|---|---|---|
| **H1** | The primary measure after a close above a volume candle differs from that after a close above a matched candle without high volume | The close above a volume candle is a bullish pattern (L1, `g#4298`) | 15m |
| **H2** | That difference is not the same when the reference candle formed at a higher-timeframe buyer zone as away from one | Volume forms against support or resistance, and that matters (L4, `g#2411`) | 15m with daily zones |
| **H3** | When price returns, after a rise, to a daily volume candle, the primary measure differs from a return to a matched daily candle without high volume | A volume candle price rose from and returned to is a buyer zone (L1, `g#1006`) | daily |
| secondary | Mirror of H1 and H2 for a close **below** a volume candle after a rise, at seller zones | L2 | 15m |
| descriptive | Volume candle at its own close, unconfirmed (they do not treat it as a signal) | L4 | 15m, daily |

Controls are matched on candle size and direction, so many are themselves "buying" or "selling" candles in the teacher's sense. H1 and H3 therefore measure what **volume adds beyond the candle's shape**, not volume against nothing.

### The five groups
| Group | Reference candle |
|---|---|
| A. Baseline | Every eligible candle, by time of day |
| B. Volume alone | Volume candle, away from any zone |
| C. Location alone | Candle without high volume, at a zone |
| D. Volume and location | Volume candle at a zone |
| E. Matched controls | Candle without high volume, away from zones |

H1 compares B with E and D with C, so each comparison has the same zone status. H2 is (D − C) − (B − E).

## 4. Definitions to approve (revised `D-131`)
**No number in this table is the teacher's, except the 3% daily buying or selling candle.**

| Item | Teacher (T) | Engineering (E), primary | Also reported (E) |
|---|---|---|---|
| Volume candle, 15m | High compared with **earlier** bars, judged by eye (L4) | Volume above every one of the previous 20 eligible candles (they mention others use 10 or 20) | previous 10 |
| Volume candle, daily | Same | Above every one of the previous 10 days | previous 20 |
| Very high | Named as a class (L4), no measure | No second threshold | percentile rank |
| Time-of-day view | none | Above the same time slot in every one of the previous 20 sessions | the two flags crossed |
| Auction volume | Ignored (`g#9441`) | The first 15m candle (holds the opening auction) is neither event nor comparison; the 16:00 bar (closing auction) is not stored | first candle included; last candle excluded |
| Range | High to low (`g#1264`); previous close when there is a gap (L1, `g#939`) | "Gap" = the candle's range does not contain the previous close | no extension |
| News gaps | Special edges (L2, `g#3221`, `g#4767`), no size given | Not applied | days with a gap in the stock's own largest 5% of earlier days flagged |
| Confirmation | Close above, while the low holds (`g#1264`) | First close above within 26 candles, before any close below the low; wicks allowed | time taken |
| Repeats | none | One event per confirming candle, latest reference | |
| Buyer zones, without volume | Prior low, broken top, buying candle of **3%** or more, breached selling candle (L1) | Swing width 3; "price rose from it" = a close 3% above; up to 120 days; ends at a daily close below | width 1; each type |
| Seller zones | Prior top, broken bottom, selling candle (L2) | Same construction | |
| At a zone | Where the volume formed is its cause (L4) | Reference range overlaps a zone known before that session | weekly zones |
| Volume-candle zones | A zone type of its own (L1) | Kept out of "location" so the factors stay separate; tested in H3 | |
| After a rise or fall | The four positions (L4) | Close against 20 candles earlier (15m) or 10 days earlier (daily) | the other value |
| Horizons | none | 15m: 1, **4**, 8 candles, session close, third session. Daily: 1, 3, **5**, 10 sessions | |

### Controls required for every result
| Concern | Control (E) |
|---|---|
| Intraday volume seasonality | Controls drawn from the same time slot; same-slot volume view reported |
| Candle geometry | Range and change bands, **never relaxed** |
| Volatility | Band of the stock's prior 14-day true range |
| Market direction | Band of SPY's move from the open to the event; daily trend state |
| Zone location | Compare only within the same zone status; H2 tests the interaction |
| Correlated observations | Resample whole sessions; stocks as a check; one event per confirming candle |
| Multiple testing | Three primary tests with Holm correction; all reported, including null ones |

**Outcome-blind check before any result.** Count how often each flag occurs, **in development only**. If "at a zone" holds for more than half of candles or under 2%, or a group has under 500 events, stop and bring a revised definition to you. Definitions may change on counts, never on price outcomes.

## 5. Procedure and controls
1. Approve §4. Write synthetic tests, including "adding later candles changes nothing earlier".
2. Download 2021 (development) first. Run integrity checks.
3. Counts only. Freeze code, definitions and data hashes in a commit.
4. Run the event study once on development. Report all pre-registered results, including null ones.
5. Only if a hypothesis passes: run 2022 (validation) once, unchanged. 2023 is an untouched reserve. No predictive outcome of 2022 or 2023 is looked at during development.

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

**Passing development** requires all of: corrected 95% range excludes zero; same sign for at least 60% of stocks with 10 or more events; same sign in each development quarter but one; still same sign without the best 5% of sessions. **Passing validation:** same sign and a 95% range excluding zero. Anything else is reported as not supported. A passing difference smaller than the costs is "predictive but not shown tradable". No result promotes a strategy.

**Size needed (rough).** To detect a difference of 0.1 standard deviation with three corrected tests needs about 2,100 independent events per group, and two to three times that because sessions move together. With development now one year (April to December 2021 after warm-up): H1 should have enough; **H2 is marginal**, since an interaction needs about four times as many; **H3 is likely underpowered**, because daily returns to a volume candle are rare. Measured in step 3.

## 7. Data plan (revised `D-131`; conditionally authorized by you for 2021 to 2023)
| Item | Plan |
|---|---|
| Market | US common shares on NYSE, Nasdaq and AMEX, plus SPY |
| Universe | Round 3 rule (price at least $5, median daily traded value at least $20M, ranked by median daily move, top 150), re-run each quarter on the previous quarter only |
| Partitions | **2021 development, 2022 validation, 2023 untouched reserve** |
| Warm-up | Q1 2021, because 2020 is outside the authorization. Development events start 2021-04-01 and early daily zones have short history |
| Stored | 5-minute regular session and daily, **unadjusted**, zstd Parquet, one copy; corporate actions beside them |
| Downloader | `scripts/acquire_volume_study.py`: resumable checkpoints with file hashes, 2021-2023 only, refuses below 5 GB free. The universe screen and split adjustment are **not written yet** |

### 7.1 Verification results (2026-12-08)
| Check | Result |
|---|---|
| Cost | Basic plan is listed as free, with history since 2016 and consolidated data older than 15 minutes (Alpaca documentation, updated 2026-11-24). Live replies carried a 200-per-minute limit, which is the Basic tier. Nothing bought or upgraded |
| Feed | `sip` worked for 2021-2023. For one SPY day, `iex` showed about 1% of consolidated volume, so it is unusable here |
| Documentation conflict | One page says only IEX needs no subscription; the FAQ allows older consolidated history. Live behaviour matches the FAQ |
| Coverage | First 2021 session and last 2023 week present |
| Volume limits | Includes odd lots and off-exchange trades, which cannot be separated in bars. Opening auction sits in the 09:30 bar; closing auction in the 16:00 bar (checked on one stock-day). Auction records are available |
| Splits | Provider's adjusted series applies **later** splits too (a 2021 NVDA price was divided by 40, including a 2024 split). So unadjusted data is stored |
| Delisted names | Price history exists for three delisted companies checked |
| **Survivorship** | **Not solved.** Those three are absent from the provider's active and inactive asset lists. Corporate-action records show two of them (cash mergers); the failed bank was not found in the months checked |
| Reused tickers | An old ticker now names a different fund; renamed companies answer to both names, so duplicates must be removed |
| Reliability | Some requests stalled through Python's library; the downloader uses `curl` with retries |
| Previous exposure | No local price file holds 2021-2023; earliest local candle is 2025-12-01. Sealed and frozen sets not opened. Parameter choices still come from 2026 work |
| Protected information | Requests named only SPY and ten large or delisted public companies, none supplying a frozen case |

**Survivorship choices.** (a) Build the candidate list from both asset lists plus corporate-action symbols, and state the remaining bias toward survivors. This needs corporate-action records after 2023 as well, names only, which I have not requested. (b) Obtain a point-in-time listing from another source, which needs its own authorization. I recommend (a) for development, with results labelled survivor-biased.

**Integrity checks.** File hashes; exchange calendar completeness including half days; duplicate or invalid candles; stock-days with missing candles excluded and counted; intraday volume against daily volume; split jumps; reused tickers.

## 8. Storage and computing
Measured on a small 2021 sample: about 34 bytes per 5-minute row and 50 per daily row in compressed Parquet. Totals are estimates.

| Item | Per year | 2021-2023 |
|---|---|---|
| Daily bars for the universe screen (about 11,000 listed symbols) | up to 0.15 GB | up to 0.45 GB |
| 5-minute bars (150 a quarter, 150 to 300 distinct symbols a year) | 0.10 to 0.25 GB | 0.3 to 0.75 GB |
| Corporate actions, manifests | small | under 0.05 GB |
| **Total** | **0.25 to 0.4 GB** | **0.7 to 1.2 GB** |

- **Free space was about 1.8 GB, below your 5 GB floor, so no bulk download was started.**
- Free space needed: about **6 GB** for 2021 alone, **7.5 GB** for all three years with a margin.
- Requests: about 5,000 a year, within the free limit; under two hours a year. Run time of the study: under an hour a year. No model calls.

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
1. Approve or change §3 and §4.
2. Free disk space to at least 6 GB, then the 2021 download can start.
3. Survivorship: choice (a) or (b) in §7.1, and whether corporate-action names after 2023 may be read.
4. Whether 2020 daily candles may be added as warm-up (otherwise development starts April 2021).
5. Later, separately: the counts step and the event study.
