---
tags: [tradinglab, research, volume, statistical-amendment, outcome-blind]
date: 2026-12-09
status: PROPOSED amendment A1 (D-135), versioned beside the frozen specification; not authorized for outcome analysis
---
# Volume study: statistical amendment A1 (`D-135`)

Amends **only the statistical method** of [[VOLUME_LOCATION_RESEARCH_SPEC_2026-12-08]]. The original matched comparison is kept as a benchmark and its feasibility failure stands ([[VOLUME_FEASIBILITY_2021_2026-12-09]]: a design-adequacy failure, not evidence about H1, H2 or H3). Diagnostics: [[VOLUME_OVERLAP_FEASIBILITY_2021_2026-12-09]]. Owner authorization for this development: message of 2026-12-09T05:40Z (2021 development data only).

## 0. What does not change
Hypotheses H1 to H3; every definition (high volume, eligibility, auction handling, range and gap, confirmation and invalidation, zones Z0, H3 geometry); horizons; the primary outcome measure and its +-5 ATR cap; smallest meaningful effects (H1 0.05, H2 0.05, H3 0.15 ATR); Holm over H1 to H3; the original adequacy thresholds; the partitions (2021 development, 2022 validation, 2023 reserve; 2022 is **not** merged into development); the original matching code and its results. A1 adds an estimator, diagnostics and inference. Nothing in A1 was tuned on outcomes; none has been computed.

## 1. Language
Results are **observational associations** between a volume class and the outcome after adjustment for characteristics known at the cutoff. They are not causal effects and are not described as such. Selection into the high-volume class depends on things the data cannot see (news, order flow).

## 2. Estimand
Let G = 1 for a high-volume reference (any-high, the original classification) and G = 0 for ordinary (no high-volume reference). X = characteristics available at the confirmation (or return) cutoff, e(X) = P(G = 1 | X). With overlap weights w = 1 - e(X) for G = 1 and w = e(X) for G = 0:

- **H1:** difference in mean outcome between the weighted high and ordinary groups, the average difference in the **overlap population** (the candles for which both classes are plausible). It is not the effect on all high-volume candles, and it does not extrapolate to high-volume candles with no comparable ordinary candle. Those candles are reported (section 5), not estimated.
- **H2:** (high - ordinary at buyer zones) - (high - ordinary outside zones), all four cells reweighted to one **common covariate population** (section 4). The zone indicator is Z0 (frozen) and is the stratum, never a covariate.
- **H3:** the H1 construction for first-return events, one per return day.

Three comparisons are pre-defined for each hypothesis:
- **A** unadjusted volume association (weights all 1).
- **B** adjustment for candle geometry and historical and market context, **without** confirmation delay.
- **C** B plus confirmation delay (15m) or, for H3, departure size and age of the reference (the corresponding timing variables). **C is the intended primary incremental-information test.** A and B are supporting.

Delay is post-reference timing, which is why B exists: the difference between B and C shows how much of any volume association travels with when confirmation happens.

## 3. Covariates (all known at the cutoff)
Candle: log defined range / ATR and its square, body share, direction. Context: log ATR / price, prior move / ATR (clipped at +-5), log dollar liquidity, log prior daily candles available, quarter. Intraday adds SPY return from the open to confirmation, time-of-day group, a wick-below flag, Z0 zone status (H1 only; a stratum in H2). C adds confirmation delay (indicators for 2, 3, 4 to 6, 7 or more candles, and its log). Daily adds SPY prior ten-day return; C adds departure size and log age. Stock identity is not a covariate; stock-level volatility and liquidity are.

## 4. Weights
1. **Propensity** by penalised logistic regression (ridge 1e-4, damped Newton). No outcome enters.
2. **H1, H3:** overlap weights. With these, weighted means of every covariate in the model are balanced exactly between the groups.
3. **H2:** overlap weights within each zone stratum, then entropy-balancing so that all four cells share one weighted covariate mean, the average of the two strata's overlap populations. Reason: the two strata's overlap populations differ materially (buyer-zone candles follow stronger prior moves and confirm earlier), and generalised four-cell overlap weights failed to balance (largest standardised difference 1.12). The common population is a compromise population; its extent is reported. This procedure is a **candidate**; H2 stays blocked until reviewed.
4. **Comparability rule (predefined):** a high event is comparable if its propensity lies inside the 0.5% to 99.5% range of the ordinary events' propensities. Coverage of the original high-volume population is reported with every result. Overlap weights are applied to all events; the rule only labels who is outside.
5. **Balance targets:** standardised difference (pooled unweighted spread, same scale for every method) below 0.10 preferred; anything above 0.20 is explained and justified before outcome authorization; the covariate set for judging balance is wider than the model (squares, products, delay indicators, wick flag, history).

## 5. Mixed references
The any-high classification is preserved. High-only, ordinary-only and mixed events are reported separately. **A high-only sensitivity analysis is required** for every hypothesis in any outcome study: the same weights and comparison C with mixed events removed from the high group. If the high-only estimate has the opposite sign or differs from the any-high estimate by more than the smallest meaningful effect, the verdict is SENSITIVE TO REFERENCE ATTRIBUTION and cannot be SUPPORTED. For H2 the zone status is kept per reference candle (events whose high and ordinary references disagree on location are counted); volume from one candle is never combined with location from another.

## 6. Inference
**Weights are re-estimated in every resample.** Clusters are resampled with multiplicities (frequency weights in the propensity fit and the means).

- Dependence structures: market sessions (H1, H2; time blocks of ten sessions for H3, with serial dependence and five-day overlapping windows) and stocks. Overlapping 60-minute windows inside a stock-session are covered by both. Repeated controls and shared weights are covered because events and comparison units are resampled together and the weights are refitted.
- Four resampling schemes are computed: sessions (or blocks) only; stocks only; stock-session cells; and the **combination** V(session) + V(stock) - V(cell) (Cameron, Gelbach and Miller 2011). The **standard error used is the largest of the combination, the session and the stock standard errors**; the interval is the estimate plus or minus the normal quantile times that error. Taking the wider of two separate intervals is not relied on alone.
- Sessions-and-stocks resampled independently (pigeonhole) was tested and rejected as too wide.
- **Validation (synthetic, known truth, 240 replications per design):** one-way schemes covered 82% to 95%; the combination and wider-of-two schemes 94.6% to 96.7%; pigeonhole 99% to 100%. Details in the diagnostics report and `registries/volume_inference_validation.json`. Limits: the designs have 25 to 60 clusters per dimension; coverage with fewer clusters is not shown.
- 10,000 resamples with the fixed seed for the real run; 200 in validation.

## 7. Multiple testing and verdict
- Two-sided normal p-values from the final standard error go through **Holm** over H1 to H3. The Holm-conservative interval is at 98.33% (1 - 0.05/3).
- A verdict needs the **precision requirement** (section 8) to have been met before outcomes were seen. The wording keeps the cases apart:
  - **INSUFFICIENT PRECISION:** requirement not met. Says nothing about the effect.
  - **NO MEANINGFUL DIFFERENCE DETECTED:** requirement met and the whole 98.33% interval lies within +-(smallest meaningful effect), including zero.
  - **DIFFERENCE BELOW MEANINGFUL SIZE:** the whole interval is within +-(smallest effect) and excludes zero.
  - **SUPPORTED IN THIS SAMPLE (observational association):** Holm-adjusted p < 0.05, estimate at least the smallest meaningful effect, 98.33% interval excludes zero, high-only sensitivity agrees (section 5), and robustness checks pass (leave out the 5% most influential clusters, same sign in all but one quarter, same sign in 60% of stocks for H1 and H3).
  - **SENSITIVE TO REFERENCE ATTRIBUTION**, **NOT ROBUST**, **INCONCLUSIVE:** otherwise.
- An inconclusive or underpowered result is not evidence that a hypothesis is false. Implemented and tested as `verdict_a1`.

## 8. Precision and effective-sample requirements (proposed)
From assumptions and the smallest meaningful effects only. A hypothesis is adequately precise if all hold:
1. Minimum detectable effect (Holm alpha 0.0167, power 0.80) is at most its smallest meaningful effect, using the weighted effective n, an assumed outcome spread sigma and a design effect of 2: MDE = 3.23 x sigma x sqrt(design effect x sum over groups of 1/n_eff). The interaction sums four cells.
2. Effective n per weighted group at least 2 x (z_alpha + z_power)^2 x sigma^2 x design effect / delta^2 (twice this for the interaction).
3. Balance (section 4.5), the original thresholds (sessions, stocks, cell sizes) and a reported coverage of the high-volume population.
Planning spreads, derived without data: about 0.4 ATR for the 60-minute outcome (ATR / 1.6 as daily standard deviation, scaled to 60 minutes, times 1.5) and about 1.5 ATR for the five-day outcome. These are assumptions for the owner to confirm; the thresholds are not lowered to declare readiness. Meeting them is necessary, not proof of power.

## 9. Zone diagnostics
Z0 (frozen), Z1 (raw range overlap), Z2 (raw low in zone), Z3 (close in zone) are **diagnostic only**; no replacement is approved and none was tuned to reach a rate below 50%.

## 10. Order of work after authorization
Recompute the planning inputs; freeze weights from the covariates alone; run A, B, C and the high-only sensitivity on 2021; report coverage, balance, effective n and intervals; Holm; verdict wording above; then, only with separate authorization, 2022 validation unchanged.

## 11. Change log
- A1 (2026-12-09): overlap weighting, H2 common population, mixed-event sensitivity, refit-in-resample inference, precision rule, verdict wording. Not yet authorized for outcomes.
