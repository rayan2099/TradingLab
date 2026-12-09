---
tags: [tradinglab, research, volume, overlap-weighting, outcome-blind]
date: 2026-12-09
status: OUTCOME-BLIND diagnostics on the 2021 development partition; no return, excursion or outcome computed; 2022 and 2023 not read; $0.00
---
# Volume study: overlap-weighting feasibility, zone diagnostics and inference validation (`D-135`)

Amendment: [[VOLUME_STATISTICAL_AMENDMENT_A1_2026-12-09]]. Original design and its failed feasibility: [[VOLUME_FEASIBILITY_2021_2026-12-09]] (unchanged). Code: `core/volume_study_overlap.py`, `scripts/volume_overlap_2021.py`, `scripts/volume_inference_validation.py`, `scripts/volume_overlap_report.py`. Event counts reproduce the earlier report exactly (yes).

## Bottom line
- **H1 can proceed to outcome authorization on this design; H2 and H3 cannot.** This is about design adequacy only. No effect has been looked at.
- **Balance is solved, overlap is not.** With confirmation delay in the model (comparison C) every one of 21 covariates is within 0.022 standardised difference for H1 (target 0.10). Without delay (B) delay stays at 0.90. The original matching left 6 covariates above 0.10 and one at 0.70.
- **Coverage is the cost:** only 65% of H1 high-volume events and 78% of H3 have comparable ordinary candles (64% at zones and 66% outside for H2). The estimand is the difference in the overlap population, not in all high-volume candles. The rest are the largest candles with the longest delays (section 4).
- **Precision:** H1 meets the proposed requirement under planning assumptions; H2 (minimum detectable about 0.10 against 0.05) and H3 (about 0.27 against 0.15) do not. Reaching them needs more events, not a looser rule.
- **Zone location:** the 58% coverage is not an artefact of the range definition. Z1 to Z3 change little and the ordinary rate stays above 50%. Zones are wide (median 1.29 ATR, about ten candle ranges) and stacked (3.78 zones per covered event).
- **Inference:** validated on synthetic data with known truth (section 11). One-way intervals undercover (82% to 95%), an independent two-way bootstrap is far too wide, and the combination of session, stock and cell variances with weights refitted reaches 95% to 97%.

## 1. Preserved
Original frozen specification, matching implementation, D-134 counts and feasibility are untouched. The original matched comparison is kept as a benchmark (section 5). Hypotheses, definitions, smallest meaningful effects (0.05, 0.05, 0.15), Holm correction, partitions and adequacy thresholds are unchanged. The new run adds zone-variant fields to blind rows; it does not change which events exist.

## 2. Overlap and balance by comparison
A = unadjusted. B = candle geometry and historical and market context, no confirmation delay. C = B plus confirmation delay (H3: plus departure size and age of the reference). Standardised differences use the pooled unweighted spread of the two groups, the same for all methods. Values are the largest absolute difference across 21 covariates (H3 17), including terms the weight model does not contain; the number above 0.20 is in brackets. Effective n is Kish's (sum w)^2 / sum w^2.

| Comparison | High events | A max (above 0.20) | B max | C max | Effective n high | Effective n ordinary | High events with comparable ordinary | Top 1% share of ordinary weight | Effective sessions / stocks, high |
|---|---|---|---|---|---|---|---|---|---|
| H1 any-high | 2,927 | 1.69 (11) | 0.90 (3) | 0.022 (0) | 2,557 | 14,287 | 65% | 28% | 189 / 224 |
| H1 high-only | 1,305 | 1.86 (12) | 0.05 (0) | 0.013 (0) | 1,250 | 12,246 | 71% | 28% | 160 / 201 |
| H1 mixed | 1,622 | 2.32 (11) | 2.05 (3) | 0.024 (0) | 1,407 | 6,762 | 49% | 42% | 186 / 212 |
| H3 any-high | 1,258 | 1.43 (6) | 0.14 (0) | 0.081 (0) | 948 | 2,230 | 78% | 7% | 140 / 209 |
| H3 high-only | 520 | 1.50 (7) | 0.09 (0) | 0.043 (0) | 430 | 1,545 | 76% | 11% | 124 / 157 |
| H3 mixed | 738 | 1.38 (7) | 0.30 (1) | 0.141 (0) | 599 | 1,883 | 78% | 8% | 121 / 185 |

**H1 balance detail (largest weighted difference)**

| Covariate | Unadjusted | B (no delay) | C (full) |
|---|---|---|---|
| log range / ATR | 1.69 | 0.00 | 0.00 |
| body share | 0.30 | -0.00 | -0.00 |
| log ATR % | -0.05 | 0.00 | 0.00 |
| prior move / ATR | 0.34 | -0.00 | -0.00 |
| SPY open to confirmation | -0.19 | -0.00 | -0.00 |
| log liquidity | -0.09 | -0.00 | -0.00 |
| time slot | -0.69 | 0.02 | 0.02 |
| at zone (Z0) | -0.19 | -0.00 | -0.00 |
| confirmation delay | 0.79 | 0.60 | -0.00 |
| delay 1 | -1.05 | -0.90 | -0.00 |
| delay 4+ | 0.74 | 0.56 | 0.00 |
| wick below before confirm | 0.18 | 0.00 | 0.00 |
| range x body | 0.80 | 0.02 | 0.02 |
| log prior daily candles | -0.10 | -0.00 | -0.00 |

Delay is the covariate that matters: high-volume candles confirm later (unadjusted 0.79), mixed events later still. It is a post-reference timing variable, so A and B ignore it by design; C is the intended primary.

**H3 balance detail**

| Covariate | Unadjusted | B (no delay) | C (full) |
|---|---|---|---|
| log range / ATR | 1.43 | 0.00 | 0.00 |
| body share | 0.29 | -0.00 | -0.00 |
| log ATR % | -0.08 | -0.00 | -0.00 |
| prior move / ATR | 0.27 | -0.00 | -0.00 |
| SPY prior 10 days | -0.11 | -0.00 | -0.00 |
| log liquidity | 0.09 | 0.00 | 0.00 |
| departure size | 0.12 | 0.00 | -0.00 |
| age | 0.18 | 0.05 | -0.04 |
| log age | 0.26 | 0.14 | 0.00 |
| closed below on return | -0.10 | 0.08 | 0.08 |
| range x body | 1.20 | 0.01 | 0.01 |
| log prior daily candles | -0.04 | 0.00 | 0.00 |

## 3. Weight distribution and concentration
Overlap weights give high events weight 1 - e and ordinary events weight e, so the ordinary candles that resemble volume candles carry the comparison. Under C for H1, 14,287 effective ordinary candles stand in for 180,727; the top 1% of ordinary candles hold 28% of their weight and the largest single weight is 0.05%. High events: 2,557 effective of 2,927. H3: ordinary 2,230 effective of 5,504, top 1% hold 7%, largest single weight 0.15%. Effective sessions and stocks under C: H1 189 sessions and 224 stocks (high), 187 and 240 (ordinary); H3 140 sessions and 209 stocks (high).

## 4. Coverage of the original high-volume population and who is left out
Predefined rule: a high event is comparable if its fitted probability lies inside the 0.5% to 99.5% range of the ordinary events' probabilities. H1 under C: 65% comparable (1,014 not). Medians with quartiles:

| Characteristic | Not comparable (H1, n = 1,014) | Comparable (H1, n = 1,913) | Not comparable (H3, n = 279) | Comparable (H3, n = 979) |
|---|---|---|---|---|
| Range / ATR | 0.58 (0.41 to 0.85) | 0.26 (0.18 to 0.39) | 3.12 (2.54 to 3.94) | 1.44 (1.07 to 1.79) |
| Confirmation delay | 4.00 (2.00 to 6.00) | 1.00 (1.00 to 2.00) | n/a | n/a |
| Prior move / ATR | 0.74 (-0.56 to 1.53) | 0.30 (-0.51 to 0.93) | 2.44 (-0.41 to 4.82) | 0.16 (-1.73 to 2.08) |
| Liquidity, median dollars | 64M | 58M | 112M | 70M |

They are the biggest candles after the largest prior runs, with the longest delays and the most liquid names. Any result applies to volume candles of ordinary-to-large size, not to the extremes, and results must say so.

## 5. Original matching as a benchmark
Same covariates and scale. Matching used 1,263 of 2,927 H1 events and 697 of 1,258 H3 events (effective controls 1,523 and 689).

| | Max difference | Covariates above 0.10 | Above 0.20 | High events used (effective n) |
|---|---|---|---|---|
| H1 original matching | 0.70 | 6 | 2 | 1,263 |
| H1 overlap weighting C | 0.022 | 0 | 0 | 2,557 |
| H3 original matching | 0.26 | 3 | 2 | 697 |
| H3 overlap weighting C | 0.081 | 0 | 0 | 948 |

## 6. H2: common population across zone strata
Two problems appeared. (a) Generalised overlap weights across the four volume-by-zone cells do **not** balance: largest difference 1.12, 11.0 covariates above 0.20. Kept as a failed benchmark. (b) The two zone strata have different overlap populations: in standardised units buyer-zone candles follow stronger prior moves (shift 1.57), have a different direction mix (0.41) and confirm earlier (-0.29 on log delay).

Candidate: overlap weights within each stratum, then each of the four cells is tilted (entropy balancing) to one common covariate mean, the average of the two strata's populations. All four cells then share the same weighted covariate means; the interaction compares groups with the same covariate profile. Largest difference across the extended set: **0.046**. Without delay (B) the same procedure leaves 0.95.

| Cell | Events | Effective n (common population) | Effective sessions | Effective stocks | Top 1% weight share |
|---|---|---|---|---|---|
| ordinary outside | 75,232 | 5,188 | 174 | 208 | 28% |
| high outside | 1,492 | 917 | 156 | 175 | 5% |
| ordinary at zone | 105,495 | 2,594 | 160 | 211 | 35% |
| high at zone | 1,435 | 879 | 149 | 179 | 5% |

Within-stratum adequacy (binary overlap weights; zone is the stratum):

| Stratum | High events | Max difference A / B / C | Effective n high / ordinary (C) | High events with comparable ordinary |
|---|---|---|---|---|
| buyer zone | 1,435 | 1.63 / 0.96 / 0.035 | 1,268 / 7,783 | 64% |
| outside zones | 1,492 | 1.76 / 0.84 / 0.025 | 1,279 / 6,469 | 66% |

The effective n of the two high cells (about 900 each) limits H2: the interaction has four cell variances, so its minimum detectable size is about twice that of a single contrast. Under the diagnostic zone definitions the high-cell effective n is Z2 962 / 883 and Z3 994 / 747 (outside / at zone), balance unchanged. The calibration is a candidate method; its inference was validated only through the generic resampling scheme (section 11), and H2 outcome analysis stays blocked.

## 7. Buyer-zone diagnostics (diagnostic only; Z0 stays the definition)
Z0 = defined-range overlap (frozen). Z1 = raw candle range overlaps. Z2 = raw low inside the zone. Z3 = close inside the zone. Overlap density = share of the candle range inside the zone (1.00 by construction for Z2 and Z3).

| Definition | Coverage high / ordinary | Zones hit per covered event (high / ord.) | Median zone width, ATR (high / ord.) | Overlap density (high / ord.) | Median zone age, sessions (high / ord.) | Prior visits 0 / 1 / 2+ (ordinary) | Ordinary events changed vs Z0 |
|---|---|---|---|---|---|---|---|
| Z0 | 49% / 58% | 4.36 / 3.78 | 1.27 / 1.29 | 0.78 / 0.90 | 40 / 34 | 8% / 39% / 53% | 0 in, 0 out |
| Z1 | 49% / 58% | 4.37 / 3.78 | 1.27 / 1.29 | 0.78 / 0.90 | 40 / 34 | 8% / 39% / 53% | 0 in, 65 out |
| Z2 | 48% / 58% | 3.78 / 3.62 | 1.33 / 1.30 | 1.00 / 1.00 | 41 / 34 | 8% / 38% / 54% | 0 in, 615 out |
| Z3 | 44% / 55% | 3.72 / 3.53 | 1.36 / 1.32 | 1.00 / 1.00 | 41 / 34 | 7% / 39% / 55% | 0 in, 5,846 out |

Zone types (ordinary events, Z0): broken high 12%, broken selling 40%, buying candle 31%, prior low 17%; high-volume events have the same mix. Cells and per-reference relationship by definition:

| Definition | High at zone | High outside | Ordinary at zone | Ordinary outside | HIGH_ONLY at / outside | MIXED: both refs at zone / neither / discordant |
|---|---|---|---|---|---|---|
| Z0 | 1,435 | 1,492 | 105,495 | 75,232 | 580 / 725 | 805 / 756 / 61 |
| Z1 | 1,433 | 1,494 | 105,430 | 75,297 | 579 / 726 | 804 / 756 / 62 |
| Z2 | 1,408 | 1,519 | 104,880 | 75,847 | 572 / 733 | 785 / 770 / 67 |
| Z3 | 1,278 | 1,649 | 99,649 | 81,078 | 500 / 805 | 745 / 824 / 53 |

Readings, with no proposal. (1) Z1 differs from Z0 for 65 ordinary events: candle gaps are rare. (2) Requiring the low (Z2) or close (Z3) inside the zone removes 615 and 5,846 ordinary events; coverage becomes 58% and 55% for ordinary and 48% and 44% for high-volume events. The ordinary rate stays above half under every definition. (3) The cause is the zones, not the candle: they are about 1.29 ATR wide against a candle range near 0.12 ATR, about 3.78 overlap each covered candle, and 85% to 92% have been visited before. (4) Location barely separates the groups (49% against 58%), so an H2 interaction would rest on a weak classifier. Per-reference zone status is kept; mixed events whose references disagree on location number 61 at Z0, so combining references is not what blurs location.

## 8. Mixed-reference events
Counts: HIGH_ONLY 1,305, MIXED 1,622, ORDINARY_ONLY 180,727 (H3: 520, 738, 5,504). Independent comparisons under C:

| Group | High events | Max difference | Effective n high | High events with comparable ordinary | Minimum detectable (planning, design effect 2) |
|---|---|---|---|---|---|
| H1 high-only | 1,305 | 0.013 | 1,250 | 71% | 0.054 |
| H1 mixed | 1,622 | 0.024 | 1,407 | 49% | n/a |
| H3 high-only | 520 | 0.043 | 430 | 76% | 0.373 |
| H3 mixed | 738 | 0.141 | 599 | 78% | n/a |

Mixed events behave differently: they confirm later (unadjusted delay difference 1.23 against 0.16 for high-only) and only about half have a comparable ordinary candle. Any-high results blend two populations. The high-only analysis is a required predefined sensitivity; its precision is marginal for H1 (minimum detectable 0.054 against 0.05). If any-high and high-only estimates differ by more than the smallest meaningful effect, the verdict is reported as sensitive to attribution and cannot be SUPPORTED.

## 9. Dependence and overlapping windows (counts only)
- **H1/H2:** 2,485 of 2,927 high events (85%) share a stock-session with another event whose 60-minute window overlaps; they sit in 2,526 stock-sessions. Ordinary: 81%. Effective sessions 183 of 251, effective stocks 226 of 349; no session holds more than 1.5% and no stock more than 1.1% of high events.
- **H3:** 76% of high events and 81% of ordinary events have another event on the same stock whose five-day window overlaps (median gap between same-stock events 4 sessions). They fall into 25 ten-session blocks (effective 22) and 226 effective stocks. A year gives about 25 time blocks, so serial dependence cannot be averaged away.

## 10. Precision requirement and what each hypothesis has
Proposed, predefined from assumptions and the smallest meaningful effects (never observed outcomes). A hypothesis is adequately precise only if: (i) the effect detectable at the Holm level (alpha 0.0167, power 0.80) is no larger than its smallest meaningful effect, using the weighted effective n, an assumed outcome spread and a design effect of 2; (ii) effective n per weighted group is at least the n required under those assumptions; (iii) balance is below 0.10, and any value above 0.20 is justified before authorization; (iv) the original thresholds for sessions, stocks and cell sizes still hold; (v) coverage of the high-volume population is reported with every result. Planning spreads are derived without data: a daily standard deviation of about ATR / 1.6, scaled to 60 minutes (square root of 60/390) and allowed 1.5 times that after confirmation, gives about 0.4 ATR; the five-day equivalent is about 1.5 ATR. These are assumptions for you to confirm; the full grid (0.2 to 0.8 and 0.75 to 2.5) is in the private JSON.

| Hypothesis | Smallest meaningful effect | Effective n per weighted group | Assumed outcome spread | Minimum detectable effect at design effect 1 / 2 / 4 | Meets requirement at design effect 2 |
|---|---|---|---|---|---|
| H1 | 0.05 | 2,557 / 14,287 | 0.4 | 0.03 / 0.04 / 0.06 | yes |
| H2 | 0.05 | 5,188 / 917 / 2,594 / 879 | 0.4 | 0.07 / 0.10 / 0.14 | no |
| H3 | 0.15 | 948 / 2,230 | 1.5 | 0.19 / 0.27 / 0.38 | no |

H1 passes at design effect 2 and fails at 4 (minimum detectable 0.056). H2 needs about four times the effective n in its high cells. H3 would need about 2,100 effective events per group at design effect 1 and 4,200 at 2, against 948 effective high events; a second year would not close that gap alone.

## 11. Inference validation on synthetic data (known truth, 240 replications each, 200 resamples)
Designs carry two dependence structures at once, a component shared within stock-session (overlapping windows), event density varying by session, repeated use of comparison units through the weights, and weights estimated from the data. Truth: 0.30 (H1-like), 0.25 interaction (H2-like), 0.15 (H3-like with an AR(1) market shock and five-day overlapping windows). All estimators are unbiased in these designs (bias 0.00 to 0.01). Monte Carlo error on a coverage figure is about 1.5 points.

| Design | Events | Scheme | 95% interval covers truth | Mean width | Rejects zero |
|---|---|---|---|---|---|
| H1-like, weights refitted | 2600 | session | 93.3% | 0.31 | 96% |
|  | 2600 | stock | 87.1% | 0.26 | 98% |
|  | 2600 | cell | 87.9% | 0.26 | 97% |
|  | 2600 | pigeonhole | 100.0% | 0.48 | 79% |
|  | 2600 | wider_of_two | 94.2% | 0.32 | 95% |
|  | 2600 | cgm | 94.6% | 0.32 | 95% |
| H1-like, weights held fixed | 2600 | session | 95.4% | 0.34 | 95% |
|  | 2600 | stock | 90.8% | 0.29 | 96% |
|  | 2600 | cell | 92.5% | 0.31 | 96% |
|  | 2600 | pigeonhole | 100.0% | 0.54 | 63% |
|  | 2600 | wider_of_two | 96.7% | 0.35 | 94% |
|  | 2600 | cgm | 96.7% | 0.36 | 94% |
| H1-like stress (equal session and stock variance) | 2600 | session | 92.9% | 0.40 | 84% |
|  | 2600 | stock | 82.1% | 0.30 | 93% |
|  | 2600 | cell | 84.6% | 0.31 | 93% |
|  | 2600 | pigeonhole | 98.8% | 0.58 | 57% |
|  | 2600 | wider_of_two | 95.4% | 0.41 | 82% |
|  | 2600 | cgm | 95.4% | 0.42 | 81% |
| H2-like interaction (common-population weights) | 2600 | session | 92.9% | 0.50 | 55% |
|  | 2600 | stock | 93.8% | 0.49 | 54% |
|  | 2600 | cell | 93.3% | 0.50 | 55% |
|  | 2600 | pigeonhole | 99.6% | 0.85 | 10% |
|  | 2600 | wider_of_two | 96.2% | 0.54 | 47% |
|  | 2600 | cgm | 96.2% | 0.55 | 45% |
| H3-like (blocks, AR(1), 5-day windows) | 898 | session | 92.1% | 0.66 | 17% |
|  | 898 | stock | 91.7% | 0.66 | 17% |
|  | 898 | cell | 92.9% | 0.67 | 18% |
|  | 898 | pigeonhole | 100.0% | 1.14 | 1% |
|  | 898 | wider_of_two | 96.7% | 0.73 | 12% |
|  | 898 | cgm | 96.7% | 0.74 | 12% |
| H3-like, weights held fixed | 898 | session | 92.9% | 0.67 | 18% |
|  | 898 | stock | 92.9% | 0.68 | 17% |
|  | 898 | cell | 93.8% | 0.69 | 18% |
|  | 898 | pigeonhole | 100.0% | 1.17 | 1% |
|  | 898 | wider_of_two | 96.7% | 0.75 | 12% |
|  | 898 | cgm | 96.7% | 0.76 | 12% |

Findings. (1) Resampling only sessions, only stocks or only stock-session cells undercovers (82% to 95%). (2) Resampling sessions and stocks independently (pigeonhole) is far too wide (99% to 100%, power collapses) and is rejected. (3) The wider of the two one-way intervals and the combination V(session) + V(stock) - V(cell) (`cgm`) reach 94.6% to 96.7% here. They are close in these designs because one structure dominated; the wider-of-two rule has no guarantee when both matter, so the adopted procedure uses the largest of the three standard errors (cgm, session, stock). (4) Refitting the weights in every resample gives intervals no wider than holding them fixed here, so weight estimation adds no extra width in these designs, but refitting is the correct procedure and is kept. (5) Limits: 25 to 60 clusters per dimension; normal intervals need enough clusters and 25 time blocks is near the lower end. The H2 calibration was checked only through this generic scheme.

## 12. Recommendation
- **H1: sufficiently supported to proceed to outcome authorization**, under comparison C as primary, with A and B reported, the restricted overlap estimand stated, both any-high and high-only analyses required, and the planning assumptions confirmed by you first.
- **H2: not ready.** Balance of the common population is fine, but the effective n of the two high cells is about 900, the minimum detectable interaction is about 0.10 against 0.05, and the zone guard is unresolved. Needs your decision on the zone definition and on whether more data may be used.
- **H3: not ready on 2021 alone.** Balance and coverage are acceptable (78%), but the minimum detectable effect is about 0.27 against 0.15 at design effect 2, only about 25 time blocks exist, and about three quarters of events share a window with another event on the same stock.

## 13. Decisions needed
1. Authorize outcome analysis for H1 only, with the stated estimand and sensitivities, or hold everything.
2. Confirm or replace the planning spread (0.4 and 1.5 ATR) and design effect (2).
3. For H2 and H3: stop at 2021, or authorize additional historical data under your rules (2022 stays validation, 2023 reserve).
4. Zone definition review for H2.
