---
tags: [tradinglab, research, volume, feasibility, outcome-blind]
date: 2026-12-09
status: OUTCOME-BLIND 2021 feasibility; no return, excursion or outcome computed; 2022 and 2023 not read; $0.00
---
# Volume study: 2021 feasibility report (`D-134`)

Specification: [[VOLUME_LOCATION_RESEARCH_SPEC_2026-12-08]]. Data: `registries/volume_study_data_manifest.json`. Code: `scripts/volume_feasibility_2021.py`, `core/volume_study_feasibility.py`, `core/corporate_actions_check.py`.

## Bottom line
- **Under the frozen thresholds none of H1, H2 or H3 is adequately sized for 2021.** Event counts are large, but only **43% of H1 events** (1,263 of 2,927), **40% to 47% of H2 events** and **55% of H3 events** find a control, against the 70% rule. Matching tolerances were not changed.
- **Cause:** volume candles are much bigger than ordinary candles. Median defined range is 0.25 ATR for matched high-volume events and 0.45 for unmatched ones, against 0.12 for ordinary events. Widening the range tolerance to a factor of 3 raises matching to 63% (H1) and 72% (H3) but worsens balance badly, to 0.74 and 1.04 (§5). Volume and candle size are hard to separate in this data.
- **Zone location is not rare:** 58% of ordinary events and 49% of high-volume events sit at a buyer zone. The earlier rule (stop if more than half) is tripped by the ordinary group (§3).
- **Corporate actions and universe checks passed** with disclosed limits (§7, §8). No hypothesis was measured.

## 1. What was run
Blind assembly of H1, H2, H3 events for 2021 from the 2020 warm-up and 2021 partition only, then matching. The blind code path never calls the return, excursion or outcome functions (a test replaces them with errors and passes). Fields holding outcomes do not exist in blind rows. Event identification uses prices up to the confirming candle, as the definitions require.

## 2. Event counts
**References and confirmations (15m).** Of 910,762 references with a classification, 10,170 are high-volume, 965 insufficient history, 9,713 not eligible.

| Reference | Confirmed | Invalidated | Expired | Incomplete |
|---|---|---|---|---|
| High volume | 3,723 | 3,656 | 2,723 | 68 |
| Ordinary | 394,800 | 411,690 | 83,382 | 9,755 |

Confirmations of references with insufficient history: 338 (excluded from both groups). Confirmations too late for four candles: 706 high, 37,578 ordinary. Window incomplete: 27 high, 3,264 ordinary.

**Events (one per confirming candle) by attribution.**

| Class | Meaning | At zone | Outside | Total |
|---|---|---|---|---|
| HIGH_ONLY | every confirmed reference high-volume | 580 | 725 | 1,305 |
| MIXED | high and ordinary references confirmed together | 855 | 767 | 1,622 |
| ORDINARY_ONLY | no high-volume reference | 105,495 | 75,232 | 180,727 |

Under the frozen rule HIGH_ONLY and MIXED events are the high-volume group. **MIXED is 55% of them**, so most high-volume events also confirm ordinary candles. Each event keeps the zone status of every reference it confirmed. In MIXED events the high reference and the ordinary references usually sit in the same zone status (796 both at a zone, 756 both outside); 70 of 1,622 differ or mix. H2 cells under the frozen rule: high at zone 1,435, high outside 1,492, ordinary at zone 105,495, ordinary outside 75,232.

Spread: high-volume events fall on 249 of 251 sessions and 342 of 349 stocks, by quarter 746, 801, 680, 700. Time of day is front-loaded: slots 1 to 5 hold 1,529 of 2,927 high-volume events, against 43,624 of 180,727 ordinary. A wick below the lower boundary before confirmation: 16% of high-volume events, 10% of ordinary. Large candle gap flags: 0 (intraday candles seldom gap 0.5 ATR).

**Daily (H3), first returns.** 4,564 returns to high-volume candles, 37,073 to ordinary, 1,071 insufficient; 41,898 repeat returns kept apart. After one event per return day: **1,258 high (520 HIGH_ONLY, 738 MIXED) and 5,504 ordinary**, on 328 stocks, by quarter 351, 291, 314, 302. The return day closed below the candle for 32 high-volume and 241 ordinary events. MIXED return days are common because one return day often touches several candles at once.

## 3. Zone location base rate
At a daily buyer zone: **58% of ordinary events and 49% of high-volume events.** The `D-130` guard said to stop and bring a revised definition if more than half of candles are at a zone. The ordinary group exceeds half, though this is the share of confirmed events, not of all candles. The H2 cells are balanced in size, which is good, but "at a zone" separates the groups weakly. No change was made; this needs your decision.

## 4. Matching feasibility (frozen tolerances)
| Group | HIGH events | Matched | Unmatched | Strict | Unique controls | Control reuse (times used: controls) | Max reuse | Effective control size | Worst weighted difference |
|---|---|---|---|---|---|---|---|---|---|
| H1 all | 2,927 | 1,263 (43%) | 1,664 | 421 | 1,977 | 1: 1931, 2: 45, 3-5: 1 | 3 | 1,523 | 0.54 |
| H1 HIGH_ONLY | 1,305 | 654 (50%) | 651 | 226 | 1,015 | 1: 990, 2: 24, 3-5: 1 | 3 | 787 | 0.22 |
| H1 MIXED | 1,622 | 609 (38%) | 1,013 | 195 | 978 | 1: 973, 2: 5 | 2 | 756 | 0.92 |
| H2 at buyer zone | 1,435 | 668 (47%) | 767 | 227 | 1,037 | 1: 1023, 2: 14 | 2 | 809 | 0.58 |
| H2 outside zones | 1,492 | 595 (40%) | 897 | 194 | 940 | 1: 908, 2: 31, 3-5: 1 | 3 | 714 | 0.49 |
| H3 all | 1,258 | 697 (55%) | 561 | 31 | 1,278 | 1: 840, 2: 277, 3-5: 140, 6-10: 21 | 9 | 689 | 0.34 |
| H3 HIGH_ONLY | 520 | 285 (55%) | 235 | 13 | 666 | 1: 545, 2: 100, 3-5: 20, 6-10: 1 | 6 | 389 | 0.33 |
| H3 MIXED | 738 | 412 (56%) | 326 | 18 | 872 | 1: 648, 2: 168, 3-5: 53, 6-10: 3 | 6 | 496 | 0.34 |

Matches by stage. H1: strict 421, drop liquidity 1, slot +-2 509, drop market 250, drop volatility 82. H2 at zone: strict 227, drop liquidity 1, slot +-2 250, drop market 145, drop volatility 45. H2 outside: strict 194, slot +-2 259, drop market 105, drop volatility 37. H3: same stock and quarter 31, same stock and year 44, same quarter, any stock 622. Strict matches with the full five controls: 2 (H1). Controls per matched event: H1 1.60, H3 2.86. Control reuse is low (H1 maximum 3, H3 9), because controls are plentiful (180,727 ordinary intraday events). The effective control size is about the number of matched events, so reuse is not what limits H1 and H2; the shortage of matchable high-volume events is.

**Balance (H1, weighted standardised differences).**

| Covariate | Before matching | After, weighted |
|---|---|---|
| log range / ATR | 1.69 | 0.19 |
| body share | 0.30 | -0.01 |
| log ATR % | -0.05 | 0.09 |
| prior move / ATR | 0.32 | 0.06 |
| SPY open to confirmation | -0.19 | -0.08 |
| log liquidity | -0.09 | -0.03 |
| confirmation delay | 0.79 | 0.54 |
| time slot | -0.69 | 0.00 |
| direction | 0.02 | 0.00 |

Time of day is balanced exactly (0.00). **Confirmation delay is not (0.54)**: high-volume candles confirm later than their controls, even within the two-candle tolerance. Range is much improved (1.69 to 0.19) but not gone. H2 strata and H3 show the same pattern; H3 range stays at 0.34 (above 0.25). Other covariates stay under 0.25.

**H2 balance.** At zone: worst 0.58 (delay). Outside: worst 0.49 (delay), prior move 0.20. The H2 interaction compares two strata with 668 and 595 matched events, below the 1,000 per cell the frozen rule asks for and well below what an interaction needs.

**H3 balance.**

| Covariate | Before matching | After, weighted |
|---|---|---|
| log range / ATR | 1.43 | 0.34 |
| body share | 0.29 | -0.05 |
| log ATR % | -0.08 | -0.03 |
| prior move / ATR | 0.28 | -0.00 |
| SPY prior 10 days | -0.11 | -0.03 |
| log liquidity | 0.09 | 0.02 |
| departure size | 0.12 | 0.03 |
| age | 0.18 | 0.06 |
| direction | 0.13 | 0.00 |

Most H3 controls (622 of 697) come from other stocks in the same quarter; only 31 matched within the same stock and quarter.

## 5. Why events go unmatched, and tolerance sensitivity (not adopted)
Defined range in ATR units, quantiles 5/25/50/75/95:

| | Matched high-volume | Unmatched high-volume | Ordinary pool |
|---|---|---|---|
| 15m | 0.1, 0.17, 0.25, 0.37, 0.56 | 0.17, 0.31, 0.45, 0.68, 1.28 | 0.05, 0.08, 0.12, 0.18, 0.32 |
| daily | 0.72, 1.03, 1.38, 1.79, 2.46 | 0.94, 1.53, 2.1, 3.04, 5.68 | 0.45, 0.64, 0.84, 1.11, 1.65 |

Unmatched events are the biggest candles, which have no ordinary counterpart of that size. Counts only, to show what would change if the range tolerance (frozen at within a factor of 1.5) were widened:

| Range tolerance | H1 matched | H1 worst difference | H3 matched | H3 worst difference |
|---|---|---|---|---|
| 1.5 (frozen) | 1,263 | 0.54 | 697 | 0.34 |
| 2.0 | 1,600 | 0.51 | 819 | 0.71 |
| 3.0 | 1,842 | 0.74 | 908 | 1.04 |

Only H3 at a factor of 3 passes the 70% rule, and its worst imbalance is then above 1.0. No setting gives both. These figures are exploratory; the frozen values stay.

## 6. Adequacy under the frozen thresholds
| | Match rate (needs 70%) | Cell sizes | Sessions or stocks | Verdict |
|---|---|---|---|---|
| H1 | 43% fails | high 2,927, ordinary 180,727 | 249 sessions | **not adequate** |
| H2 | 43% fails (47% at zone, 40% outside) | smallest cell 1,435 (passes 1,000) | 249 sessions | **not adequate** |
| H3 | 55% fails | 697 matched (passes 300) | 328 stocks | **not adequate** |

Passing these thresholds would not prove power, since power depends on outcome variance, which was deliberately not looked at. Earlier rough sizing asked for about 2,100 independent events per group for H1 before accounting for clustering; 1,263 matched events across 249 sessions is below that.

## 7. Corporate actions
Reviewed for the 349 stocks and SPY, warm-up included. A split is applied only if the unadjusted prices show it on the recorded day (or within five sessions); otherwise it becomes a reset and observations within 120 daily candles after it are excluded.

| Result | Count |
|---|---|
| Confirmed on the recorded day (reverse, large) | 18 |
| Confirmed (forward, large) | 1 |
| Record shows no price change on the day (reverse, large) | 1 |
| Price change does not match the ratio (medium) | 2 |
| Record with no bars around it | 2 |
| Spin-off or unit split (always a reset) | 1 |
| Split-like jump with no record (ratio 2 or more, matching volume) | 2 |
| Ticker-change junction with a jump over 25% (reset) | 9 |

No record among these stocks had a ratio below 1.5, and none was a small stock dividend, so the small-ratio rule (cannot be verified, treated as unresolved) did not bind in 2021. Ratios under 2 without a record cannot be told from genuine moves and are not searched. **Excluded:** 746 stock-sessions (2% of about 38,000) and 178 daily events (2.6% of 6,940).

## 8. Universe integrity
| Check | Result |
|---|---|
| Screening window ends before each 2021 quarter starts | yes, all four |
| Selection recomputed from daily bars cut off at the window end equals the stored lists | yes, all four |
| Events outside the stock's member quarters | 0 intraday, 0 daily |
| H3 chronology (reference, then departure, then return) violated | 0 |
| H3 events whose reference lies in an earlier quarter | 1,483 of 6,762 |
| of those, reference before the stock's first member quarter | 848 |
| Same company twice in one quarter's list | none |
| Members with a ticker change (stitched as one series) | 60 of 349 |
| Member quarters with under 130 prior daily candles | 43 of 600 |
| Member quarters with under 22 prior intraday sessions | 2 |
| Events with under 130 prior daily candles | high 189 of 2,927; ordinary 8,257 of 180,727; daily 542 of 6,762 |

Eligibility is assessed at the event date: an event counts only if its session (H3: return day) falls in a quarter in which the stock was selected. For H3 that means a reference candle may be older than the stock's selection; it uses only that stock's own earlier bars, so no information from the selection leaks in. Events with short history are kept and flagged, because the definition asks for 120 candles and does not say to drop shorter ones; they are 6.5% of high-volume and 4.6% of ordinary events, a small imbalance. The recomputation uses name-change records dated after the window only to decide whether a ticker's current name describes the old company.

**Limits.** The lists lean toward survivors: 149 of 631 selected tickers over 2021 to 2023 are in none of the provider's asset lists, and a company in no list and no record stays invisible. About 3% of stock-sessions miss some 5-minute bars, which makes some 15-minute candles ineligible and removes quieter names disproportionately.

## 9. Decisions for you
1. **Matching:** keep the frozen tolerances and accept that H1 to H3 cannot be run as adequate on 2021, or approve a change (for example matching on confirmation delay differently, a wider range band with a stricter balance rule, or a regression adjustment instead of matching). I recommend deciding this before any outcome is looked at.
2. **Zone location:** whether a 58% base rate for "at a zone" is acceptable, or whether the zone definition should be tightened (for example a smaller lookback or a visits limit).
3. **Power:** whether to add 2022 to the development sample (it is currently the validation year), since 2021 alone is likely to give inconclusive results.
4. **Outcome analysis:** still not authorized.
