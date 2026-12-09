---
tags: [tradinglab, research, volume, zones, specification]
date: 2026-12-08
status: SPECIFICATION FROZEN (D-133); implemented and tested on synthetic data only; NOT authorized to run; $0.00; V1 and V2-01 frozen
---
# Volume candles and zone location: research specification (`D-130`, `D-131`, final amendments `D-133`)

## Bottom line
- H1, H2 and H3 are approved as research hypotheses, with your consolidated amendments (§3 to §6).
- **Nothing here is teacher-certified.** The teacher gives no volume number and judges by eye. The only teacher number used is the 3% daily buying or selling candle.
- Code: `core/volume_study.py` (definitions), `core/volume_study_run.py` (assembly and evaluation). Synthetic tests only. **No hypothesis has been run on market data**, not even event counts.
- Data status and checks: `registries/volume_study_data_manifest.json`.
- Statistical amendment A1 (`D-135`, proposed, not authorized): [[VOLUME_STATISTICAL_AMENDMENT_A1_2026-12-09]]; diagnostics [[VOLUME_OVERLAP_FEASIBILITY_2021_2026-12-09]]. Section 6.3 below is the original method and remains the benchmark.
- Outcome-blind 2021 feasibility (`D-134`): [[VOLUME_FEASIBILITY_2021_2026-12-09]]. It finds H1 to H3 not adequately sized under the frozen thresholds. Nothing has been measured.
- §11 lists the choices I made where your text left room. Please read those before authorizing a run.

## ملخص بالعربية
- ثلاث فرضيات معتمدة للبحث: الإغلاق أعلى شمعة كميات، وتأثير منطقة المشتري اليومية، والرجوع إلى شمعة كميات يومية.
- لم يحدد الأستاذ رقماً للكميات العالية، وكل الأرقام هنا اختيارات هندسية، عدا الشمعة اليومية 3%.
- لم يُنفَّذ أي اختبار على بيانات السوق، ولن يبدأ إلا بإذن منفصل منك.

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

## 2. Earlier implementations (as of `D-130`)
| Piece | Where | Does | Gap for this study |
|---|---|---|---|
| Volume test | `practice/engine.py::is_volume_candle` | Higher than all previous N (10 daily, 20 on 15m); can skip first and last candle | No gap rule, no time-of-day view |
| Volume origins and close history | `core/perception.py::candidate_areas` | Previous 10; first close above and below | Describes only |
| Volume ratio | `runtime/reasoning.py::volume_evidence` | Ratio to median of 20, no threshold | A third definition; not used here |
| Buyer and seller zones | `practice/engine.py::buyer_zones`, `seller_zones` | Prior low and high, broken high and low, buying and selling candles, volume zones, Fibonacci | Not independently checked |
| Bar cleaning and 60m building | `core/deterministic_engine.py` | Regular-session, closed candles | None |
| Daily trend state | `core/structural_trend.py` | V1 gate | Not used in this study |
| Cost settings and price path | `core/v2_outcomes.py` | Standard library, three cost settings | Not needed for the event study itself |
| Partitions, seals, hashes | `scripts/historical_dataset.py`, `scripts/v2_experiment.py` | Pattern to copy | New manifest |
| Download and universe screen | `scripts/acquire_alpaca_sip.py`, `scripts/screen_universe_r3.py` | Provider used before | Needs date-based screen, delisted names, compressed storage |

V1 reads no volume and is not touched. The study has its own definitions in `core/volume_study.py` and `core/volume_study_run.py`, because the approved rules differ from the earlier ones.

## 3. Approved hypotheses
| ID | Hypothesis | Frame |
|---|---|---|
| **H1** | A confirmed close above a high-volume candle gives a different outcome distribution from a confirmed close above a comparable ordinary-volume candle. Same confirmation and invalidation for both | 15m |
| **H2** | What high volume adds changes when the reference candle formed at a daily buyer zone already established. Four cells: high or ordinary volume, at or outside buyer zones; the test is the **interaction** | 15m with daily zones |
| **H3** | After an upward departure, a return to a historical high-volume candle differs from a return to a comparable ordinary one. Same departure, return and invalidation for both | daily |

Teacher's ideas behind them: close above a volume candle (L1, `g#4298`); volume against support matters (L4, `g#2411`); a volume candle price rose from and returned to (L1, `g#1006`). The comparisons are engineering. The seller-side mirror is secondary and descriptive.

## 4. Candle, volume, range and confirmation definitions
### 4.1 Candles and auctions
- Stored data are raw 5-minute bars from 09:30 to the 16:00 bar inclusive, and daily bars. Nothing auction-affected is deleted.
- A 15m candle is built from three 5-minute bars in slots from 09:30. With any of the three missing it is **incomplete**.
- **Eligible** for volume classification and as a reference-window member: complete, in a full session, and not the 09:30 candle (it holds the opening auction).
- The 15:45 candle is eligible. The bar timestamped at the close time (16:00, or 13:00 on short days) and anything later is kept apart and never merged into it.
- **Shortened sessions:** no events and no reference-window members; the data are kept.
- **Provider convention:** a bar's timestamp is its start; the opening auction prints inside the 09:30 bar and the closing auction inside the bar starting at the close. The manifest reports how often those two bars exceed every other bar.
- Daily volume includes auction, off-exchange and extended-hours trading and cannot be separated.

### 4.2 High volume
| Frame | HIGH when | Otherwise |
|---|---|---|
| 15m | volume **strictly above each** of the previous 20 eligible candles (A) **and** strictly above the same slot in each of the previous 20 eligible sessions (B) | ORDINARY, with A and B recorded |
| daily | strictly above each of the previous 10 daily candles | ORDINARY |

A window that cannot be filled (15m: within the previous 30 full sessions) gives INSUFFICIENT, excluded from both groups. Volume relative to the maximum and median of each window is stored as a continuous measure. Thresholds are not to be tuned.

### 4.3 Range and gaps
Raw high, low, range and OHLC are never overwritten. When the previous completed close lies outside the candle, the **defined range** extends to it. Gap direction and size are recorded. Large candle gap: at least 0.5 of the prior 14-day ATR (flag only; no claim about news). Boundaries are analytical levels, not executable prices.

### 4.4 Confirmation (H1, H2)
- Reference: any eligible candle after 09:30. Confirmation: the first later candle **of the same session** closing strictly above the defined upper boundary, within 26 candles.
- A close below the lower boundary first = INVALIDATED, permanently. A wick below does not invalidate and is recorded.
- Session ends first = EXPIRED. An incomplete candle before resolution = INCOMPLETE. Each state is counted.
- One event per confirming candle (§11, choice 1). Cross-session confirmation is not part of this experiment.

## 5. Zones, direction and the H3 return
### 5.1 Daily zones (H2)
Built only from daily candles **completed before the session** of the 15m reference candle, so neither it nor the unfinished day can form its own zone.

| Type | Origin candle | Zone | Departure (3%, engineering) | Known at |
|---|---|---|---|---|
| prior bottom | lowest low of 3 candles each side | its defined range | close above its top by 3% | later of third right-side candle and departure |
| buying candle | daily change of at least **3% (teacher)** | its lower edge to its close | close above that close by 3% | later of the candle and departure |
| broken top | highest high of 3 candles each side, later closed above | its defined range | close above its top by 3% | later of breach, right side and departure |
| breached selling candle | daily fall of at least 3%, later closed above | its defined range | close above its top by 3% | later of breach and departure |

Origin within the previous 120 daily candles. **Invalidated** by a daily close below the lower edge. **Location:** the reference candle's defined range overlaps the zone. Recorded per zone: type, origin, known-at day, edges, age, prior visits (separate episodes of touching after known), invalidation state, share of the reference range inside. Volume-candle zones are left out of location on purpose. Seller zones mirror these.

### 5.2 Rise and fall
Close of the reference candle against the close **20 completed 15m candles earlier** (intraday) or **10 daily candles earlier** (daily): higher = rise, lower = fall, equal = flat. The size of that move, divided by ATR, is a matching variable.

### 5.3 H3 return
1. Reference candle: any daily candle with a volume classification.
2. **Departure:** a later close at least 3% above its upper boundary.
3. **Return:** the first candle after the departure whose low reaches the upper boundary. Known at that day's close.
4. A close below the lower boundary before the return ends the candidate. The return day's own close is recorded, and never used to accept or reject the event.
5. Maximum age from reference to return: 120 daily candles. First return is primary; repeats are counted separately.
6. One event per return day (same rule as H1).

## 6. Outcomes, matching and statistics (frozen before any outcome)
### 6.1 Outcomes
| | H1, H2 | H3 |
|---|---|---|
| Observed price | confirming close | return-day close |
| Achievable proxy (start) | next candle's open | next day's open |
| End | close of the 4th candle, same session | close of the 5th day |
| **Primary measure** | (stock return − SPY return) / prior 14-day ATR as a share of price | same |

Confirmations too late for four candles are counted separately; no overnight movement enters H1 or H2. H3 reports regular-session and overnight parts separately, and the gap before entry. Secondary, descriptive: median and quantiles, share positive, best and worst move, return from the observed price, per quarter and stock. These are event studies, not strategies, and ignore fills and costs.

### 6.2 Matching
Controls are ORDINARY events. Up to 5 nearest per HIGH event, with replacement, from a different session. Distance = sum of gaps divided by tolerances; ties by date.

| Variable | 15m | daily |
|---|---|---|
| Exact | stock, quarter, direction, zone status | direction |
| Time of day | same slot | n/a |
| Defined range / ATR | within ×1.5 | within ×1.5 |
| Body share of range | ±0.25 | ±0.25 |
| ATR % | within ×1.5 | within ×1.5 |
| Prior move / ATR | ±1.0 | ±1.5 |
| Market | SPY open to confirmation ±0.5% | SPY prior 10 days ±2% |
| Liquidity (median traded value, 20 days) | within ×3 | within ×3 |
| Other | confirmation delay ±2 | departure size ±5 points, age ±30 days |

If none fit, relax in order. 15m: drop liquidity; slot ±2; drop market; drop volatility. Candle shape, direction, zone status and delay never relax. Daily: same stock and quarter; then same stock and year; then any stock in the quarter. Same-stock daily controls within 5 sessions are excluded. Unmatched events, the relaxation step used and standardised differences per variable (flag above 0.25) are reported. Matching never sees an outcome (tested).

### 6.3 Statistics
- **Estimate:** mean matched difference (H1, H3); H2 = that mean at buyer zones minus the mean outside.
- **Extremes:** outcomes capped at ±5 ATR units for the estimate; uncapped values and medians reported.
- **Missing:** an event or control without a complete outcome is excluded and counted by group.
- **Estimator (changed in `D-134` to account for reused controls):** each HIGH event gives its controls weight 1/k each; a control used by many events carries a large total weight. The estimate is the mean event outcome minus the weighted mean control outcome. It equals the mean of the matched differences. H2 is that estimate at buyer zones minus the same outside them.
- **Uncertainty:** 10,000 resamples with a fixed seed. **Events and controls are resampled together in clusters**, so a control that is reused, an event day shared by many events, and a control day all enter the spread. Clusters: whole sessions for H1 and H2 (every stock on a day moves with the market, and 60-minute windows inside a session overlap); blocks of 10 sessions for H3 (five-day windows overlap, and stocks move together). Resampling by stock is run as well, for dependence within a stock. **The wider of the two intervals decides the verdict.** Same-stock daily controls within 5 sessions of an event are never used, so an event and its control never share an outcome window. The effective control sample size and the largest reuse are reported with every result.
- **Multiple testing and the verdict:** two-sided resampling p-values for H1, H2, H3 go through Holm. A hypothesis is SUPPORTED IN THIS SAMPLE only if all hold: Holm-adjusted p below 0.05; the estimate is at least the smallest meaningful effect; the sample is adequate; the robustness checks pass. The 95% interval is reported with it, together with the interval at 1 - 0.05/3 (what a Bonferroni correction over three tests would require); if Holm accepts but that wider interval includes zero, the result is flagged borderline. NO MEANINGFUL DIFFERENCE DETECTED needs the whole 95% interval inside plus or minus the smallest meaningful effect. Everything else is INCONCLUSIVE or DIFFERENCE BELOW MEANINGFUL SIZE, and neither is evidence against a hypothesis. Meeting the sample thresholds is necessary, not proof of power.
- **Smallest meaningful effect:** 0.05 ATR units (H1, H2), 0.15 (H3).
- **Adequate sample:** at least 70% of events matched, and for H1 and H2 at least 1,000 events in every compared cell and 100 sessions; for H3 at least 300 matched events and 60 stocks.
- **Robust:** same sign without the 5% of sessions that help most, in all quarters but one, and (H1, H3) in 60% of stocks with 10 or more events.
- **Verdicts:** supported in this sample; not robust; difference below meaningful size; no meaningful difference detected (whole interval inside ±smallest effect); otherwise **inconclusive**. Inconclusive is not evidence against a hypothesis.

## 7. Data (`D-132`)
- US exchange-listed shares plus SPY, consolidated feed only, unadjusted OHLCV, ticker as traded at the time.
- Universe per quarter, from the previous quarter only: price at least $5, median daily traded value at least $20M, 55 days or more, top 150 by median absolute daily change.
- Candidates: provider's active and inactive lists plus tickers in corporate-action records, including names (only) from after 2023. These are never predictive inputs.
- Partitions: **2020 warm-up** (daily from 1 June, 5-minute from 1 October), **2021 development**, **2022 validation**, **2023 untouched reserve**. The loader cannot read a later partition than the one asked for (tested).
- **Splits** are applied only inside the loaded data; every rule is a ratio, so this equals as-of adjustment (tested: a split creates no event). Spin-offs and unit splits cannot be adjusted: observations spanning one are excluded. Dividends are not adjusted.
- Counts, completeness, hashes and survivorship: `registries/volume_study_data_manifest.json`.

## 8. Procedure after authorization
1. Counts only on 2021: groups, match rates, adequacy. Definitions may not change on price outcomes.
2. Run the study once on 2021 and report everything.
3. Only if you authorize it: 2022, unchanged. 2023 stays untouched.

With one development year H1 is likely to be adequately sized, H2 marginal and H3 likely inadequate. These are expectations, not counts.

## 9. Disclosure accounting (frozen 23-case set)
`EV-18`, `EV-19` and `EV-22` stay unchanged and flagged. Some cases also carry the earlier market-day overlap mark. Any future assessment reports: all 23 cases; and the set without the **union** of both groups, each case removed once, with the reason or reasons listed. The rule is in `registries/evalset_v1_exposure_flags.json`. Which cases carry the day mark is part of the case key and is kept private.

## 10. Remaining uncertainties
1. Code may call "high" what the teacher would not, and the reverse. Their Saudi examples cannot be checked numerically.
2. Whether their Saudi practice carries to US shares; they report no US experience (`g#4222`).
3. US volume includes off-exchange and block trades.
4. The universe leans toward survivors where a company is missing from every list and record.
5. A ticker that changed through a reverse split without a name-change record would appear as two companies.
6. Auction placement is the provider's convention, not documented per trade in bars.
7. Of 92 large split records for universe stocks, 88 show the price change on the recorded ex-date. Two moved by more than expected on that day, and **two show no price change on the ex-date** (a recorded 20-for-1 reverse split in 2020 and one in 2022), so a split may be dated off by a day or more. A real unadjusted jump could slip into the study; the counts step will look for jumps beyond a factor of 3 without a record.
8. About 3% of member stock-sessions lack one to three 5-minute bars, and 1% to 2.5% lack more. Incomplete 15m candles are not eligible, which removes quieter names' candles disproportionately.

## 11. Choices I made where your text left room (please check)
1. **One event per confirming candle:** HIGH if any reference it confirms is HIGH (latest such), else the latest ORDINARY one. So ordinary events never share an outcome with high ones.
2. **Short sessions** excluded from events and reference windows.
3. **H3 "established rise"** means the 3% departure after the candle; the 10-day move at the candle is matched, not required.
4. A return day that closes below the candle still counts, and is flagged.
5. The 3% departure applies to all four zone types, and zone edges use the previous close on a gap.
6. Matching tolerances, smallest meaningful effects, sample-adequacy numbers and the ±5 cap are my engineering judgement.
7. Daily warm-up starts 1 June 2020, because 120 days of zone history plus the 10-day volume window do not fit in July to December.
8. H3 maximum age is 120 days, the same as the zone lookback.

## 12. Authorization still needed
The counts step and the event study on 2021. Nothing else is open.
