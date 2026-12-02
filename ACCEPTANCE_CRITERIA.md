# ACCEPTANCE_CRITERIA.md — TradingLab

> Quantitative acceptance thresholds are **defined and frozen here before** evaluating the final
> holdout dataset. Scaffold only for now: actual numeric thresholds require the labelled benchmark
> (currently BLOCKED on owner holdouts). Until thresholds are filled, no readiness claim is made.

## Guiding principles

- Passing unit tests ≠ competence. Completing 1,000 examinations ≠ readiness.
- Profitability is never claimed from a small sample.
- Methodology is never modified to improve scores.

## Dimensions & metrics

### Engineering reliability
- Investigation completion rate; structured-response validity; data integrity; numerical
  consistency; autonomous-navigation reliability.
- Target: TBD (measured on a reproducible harness).

### Methodological competence
- Zone / obstruction / volume classification accuracy; entry-model recognition; multi-timeframe
  reasoning; citation accuracy.
- Target: TBD. **Citation accuracy must distinguish "reference exists" from "reference supports".**

### Trading judgment
- Valid-opportunity recognition; false-positive entry rate; missed-opportunity rate; appropriate
  abstention; confidence calibration.
- Target: TBD (requires independently labelled cases).

### Financial performance (paper first)
- Net expectancy; profit factor; max drawdown; risk-adjusted return; transaction costs; slippage
  sensitivity; consistency across market conditions.
- Target: TBD. Paper replication of SAR 1,000 → 1,100 is an *experimental objective*, not a
  readiness gate by itself.

## Current measured state (2026-12-02)

| Dimension | Measured value |
|---|---|
| Tests | 105 pass / 4 skip (private data) |
| Independently validated examinations | 0 |
| Paper trades | 0 |
| Semantic accuracy | `null` |
| Real-money | disabled (policy) |

## Freeze policy

Before any holdout evaluation, fill the numeric targets above and record the date + dataset hashes
here. The holdout must be excluded from all development (see `runtime/holdout_guard.py`).
