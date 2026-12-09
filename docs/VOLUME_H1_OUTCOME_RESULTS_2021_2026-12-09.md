---
type: research-result
status: IMPLEMENTED and executed once (2021 development only); not independently validated; observational association, not causal
---
# H1 outcome study, 2021 development partition (D-136)

Executed once under the owner's authorization of 2026-12-09 (06:57 UTC), amendment A1, frozen outcome definition, frozen 10,000 resamples. 2022 and 2023 were not read. Cost `$0.00`. No model call. Script: `scripts/volume_h1_study_2021.py`; pre-outcome gate: `scripts/volume_h1_gate.py`. Raw JSON stays beside the data (not committed).

## 1. Result in one paragraph

Verdict (`verdict_a1`, pre-set wording): **NO MEANINGFUL DIFFERENCE DETECTED**, in the sense that the whole multiplicity-aware 98.33% interval for the primary comparison C, -0.006 to +0.043 ATR, lies inside the pre-set meaningful size of ±0.05 ATR. The point estimate is positive and small: +0.018 ATR (about +11 bp), 95% interval -0.002 to +0.038, p = 0.072, Holm-adjusted p = 0.215. It is not statistically significant, and it is fragile: it turns negative (-0.006) when the 5% most influential sessions are removed, and only 51% of stocks agree on its sign, so the A1 robustness check FAILS. The high-only sensitivity is larger (+0.039 ATR) but its interval cannot exclude a meaningful effect, and the mixed-reference events show zero. This is benchmark-relative predictive information in an overlap population, not trading profitability.

## 2. What was estimated

Outcome: stock return minus SPY return over the next four 15-minute candles (entry at the next open, same session, no overnight), divided by the prior 14-day daily ATR as a proportion of price. Cap ±5 ATR (`WINSOR`); only 3 of 183,654 events reached it, so capped and uncapped results are identical to four decimals. Missing or incomplete windows had already been removed outcome-blind (D-134): 183,654 events (2,927 high, 180,727 ordinary), identical to the blind set.

Estimator: overlap-weighted difference in mean outcome, high minus ordinary, over all events. The primary estimator keeps every event and downweights those outside the comparable range; outside-range high events carry 18.9% of the high weight and outside-range ordinary events 18.7% of the ordinary weight (`D-136` gate, before any outcome was read). Weights depend only on covariates available at the confirming candle and are refitted in each of 10,000 resamples.

## 3. Comparisons (ATR units; 98.33% = Holm-aware interval for three hypotheses)

| Comparison | Estimate | Final SE | 95% interval | 98.33% interval | p | Max weighted SMD | Effective n high / ordinary |
|---|---|---|---|---|---|---|---|
| A unadjusted | +0.0241 | 0.0108 | +0.003 to +0.045 | -0.002 to +0.050 | 0.026 | 1.69 | 2,927 / 180,727 |
| B geometry and context, no delay | +0.0154 | 0.0096 | -0.003 to +0.034 | -0.008 to +0.038 | 0.108 | 0.90 | 2,724 / 19,230 |
| **C full, with delay (PRIMARY)** | **+0.0183** | 0.0102 | **-0.002 to +0.038** | **-0.006 to +0.043** | **0.072** | 0.022 | 2,557 / 14,287 |
| C high-only references | +0.0392 | 0.0170 | +0.006 to +0.072 | -0.001 to +0.080 | 0.021 | 0.013 | 1,250 / 12,246 |
| C mixed references | +0.0001 | 0.0085 | -0.017 to +0.017 | -0.020 to +0.020 | 0.990 | 0.024 | 1,407 / 6,762 |
| C comparable range only (outside removed, weights refitted) | +0.0170 | 0.0084 | +0.001 to +0.033 | -0.003 to +0.037 | 0.043 | 0.018 | 1,897 / 23,192 |
| Original matching (benchmark) | +0.0131 | n/a | -0.008 to +0.035 (session) | n/a | 0.240 (session), 0.186 (stock) | n/a | 1,263 matched of 2,927 (43%) |

Reading: adjusting for geometry and delay moves the estimate from +0.024 to +0.018 and widens the doubt; only A is nominally significant at 95%, and none survives the three-hypothesis Holm protection (adjusted p for C = 0.215). The original matching benchmark, with less than half of the high events matched, points the same way (+0.013).

Economic size, from the same weighted differences in basis points of price: A +16.0 bp, B +8.6 bp, C +11.3 bp (95% interval -4.3 to +26.9), high-only +24.8 bp, mixed -0.4 bp. For scale: 0.05 ATR is the meaningful threshold; at this universe's mean ATR of about 7.7% of price (the daily ATR measured by the frozen definition) that is roughly 39 bp over one hour. No cost, spread, slippage or capacity is included, so none of these is a profitability claim.

## 4. Inference detail (primary C, capped)

Standard errors by scheme: session 0.0097, stock 0.0093, session-by-stock cell 0.0087, independent two-way (pigeonhole) 0.0157, CGM combination (session + stock − cell variance) 0.0102. Combined variance 1.0e-4 = 0.9e-4 (session) + 0.9e-4 (stock) − 0.8e-4 (cell). The reported standard error is the largest of CGM, session and stock (0.0102), as pre-specified in A1; the pigeonhole interval is shown only as a conservative reference. Multiplicity: Holm over the frozen H1, H2, H3 family with H2 and H3 entered at p = 1, so the primary adjusted p is 3 × 0.0715 = 0.215. Intervals at 98.33% are the corresponding multiplicity-aware intervals.

Precision (planning assumptions approved by the owner: outcome spread 0.4 ATR, design effect 2, sensitivities 1 and 4): minimum detectable effect for C is 0.039 ATR at design effect 2 (about 0.028 at 1 and 0.056 at 4), below 0.05, and the observed standard error of 0.0102 implies a minimum detectable effect of about 0.029 at 80% power and 5% size. The design is therefore informative about effects of the meaningful size, and the lack of a meaningful effect is supported by the interval, not by a failure to reject. The same planning basis gives about 0.054 for the high-only subset, which is marginal, and that subset's interval does include 0.05.

## 5. Consistency and concentration (C, capped; uncapped identical to 4 decimals)

- Per quarter (descriptive, weights fixed at the full-sample fit): Q1 +0.023, Q2 +0.007, Q3 +0.019, Q4 +0.027. All four are positive; every quarterly 95% interval includes zero (for example Q3 -0.006 to +0.045, Q2 -0.029 to +0.044).
- Per stock (116 stocks with at least 10 high and 10 ordinary events): median +0.003; 10th to 90th percentile -0.111 to +0.145; same sign as the pooled estimate in 51% of stocks (rule: at least 60%). Stock-level estimates are noisy (few events each) and are not a test.
- Sessions: the 5% most influential sessions hold 26% of the absolute influence; removing them turns the estimate to -0.006 (rule: same sign). The single largest session holds 4.2%.
- Robustness check (A1: same sign without influential sessions, at least 3 of 4 quarters, at least 60% of stocks): **FAILED** (quarters pass, the other two fail).
- Weight concentration (C): effective n 2,557 of 2,927 high (87%) and 14,287 of 180,727 ordinary; the largest single weight is below 0.05% of its group.

## 6. High-only and mixed references

The any-high classification is preserved. High-only (1,305 events whose references were all high-volume): +0.039 ATR (+25 bp), 95% interval +0.006 to +0.072, p = 0.021, Holm-aware 98.33% interval -0.001 to +0.080. Mixed (1,622 events with both high and ordinary references): +0.000 ATR. The difference between the two (about 0.039) was not a pre-registered test and is not significant evidence of heterogeneity on its own; it shows that the pooled +0.018 is a blend of a mildly positive high-only part and a null mixed part. The A1 wording "SENSITIVE TO REFERENCE ATTRIBUTION" was not triggered by its rule. Because the high-only interval cannot exclude 0.05, nothing here supports calling high-only effects negligible.

## 7. Limitations

- Estimand: overlap population. 65% of high events have comparable ordinary candles; the largest, slowest-confirming candles are under-represented. Results do not describe those.
- Observational association, not causal; one year, one development partition; no validation yet (2022 is reserved).
- Planning σ and design effect are assumptions (owner-approved), not measurements; intervals use the observed dependence.
- 116 stocks, 251 sessions, about 25 effective weeks of independent variation; stock-level and quarter-level checks have low power.
- The robustness failure and the high-only versus mixed gap are exploratory observations on the development set; no tuning was done and none is proposed.
- The outcome is benchmark-relative (stock minus SPY) and excludes costs, so it is not executable profitability.

## 8. Process notes

One execution. Dry run on placeholder noise outcomes (random numbers, never real outcomes) tested the pipeline; the real assembly path was checked against blind rows on one stock without printing any outcome. The real run reproduced the blind event set exactly. Refit uses a warm-started three-step Newton iteration (maximum weight error about 4e-8 against a converged fit). No parameter was changed after outcomes were seen. H2 and H3 were not run. Not run: 2022, 2023, any optimization, any trading-agent integration.
