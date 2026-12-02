# ACCEPTANCE_CRITERIA.md — TradingLab

> Quantitative acceptance thresholds, **defined and justified 2026-12-02 and frozen here before**
> evaluating the final holdout dataset. Measurement is currently BLOCKED on the owner's holdout
> labels (B001/B002/B003), but the targets below are fixed so they cannot be tuned *after* seeing
> results. Until every gate is measured and met, no readiness claim is made.

## Guiding principles

- Passing unit tests ≠ competence. Completing 1,000 examinations ≠ readiness.
- Profitability is never claimed from a small sample.
- Methodology is never modified to improve scores.
- Every threshold below is justified by the *nature* of the metric (objective vs. expert-subjective)
  and by the fail-closed risk philosophy, not by observed results.

## 1. Engineering reliability (mechanical; near-perfect is expected)

| Metric | Threshold | Justification |
|---|---|---|
| Investigation completion rate | ≥ 99 % | the deterministic harness must not crash mid-case; a crash is a defect, not a trading result |
| Structured-response validity | 100 % (after one repair) | the JSON contract is strict by design; a second violation fails closed, so a surviving proposal is contract-valid |
| Data integrity | 100 % | every event/registry chain must verify (sha256); any mismatch invalidates the run |
| Numerical consistency | 100 % | deterministic arithmetic/geometry must be self-consistent (entailment checker) |
| Autonomous navigation reliability | ≥ 99 % | chart ops must not error on valid input; unexpected errors are defects |

## 2. Methodological competence (on the independently labelled benchmark)

| Metric | Threshold | Justification |
|---|---|---|
| Entry-model recognition | ≥ 90 % | pattern geometry is deterministic and objective; errors here are implementation defects |
| Citation accuracy (existence **and** support) | ≥ 95 % | a cited rule/evidence id must exist *and* actually support the claim (entailment) |
| Zone classification accuracy | ≥ 80 % | market-maker-zone identity is inherently somewhat expert-subjective, so a 95 % bar would be unrealistic |
| Obstruction classification accuracy | ≥ 80 % | same expert-subjectivity; "is it really an obstruction" is an interpretation |
| Volume interpretation accuracy | ≥ 80 % | "high/very high" is an expert visual call (the engine only provides ratio/rank) |
| Multi-timeframe reasoning | ≥ 75 % | cross-timeframe zone/pattern agreement is the hardest skill; errors expected while it is learned |

## 3. Trading judgment (on the labelled benchmark)

| Metric | Threshold | Justification |
|---|---|---|
| Valid-opportunity recognition (recall) | ≥ 70 % | fail-closed abstention deliberately trades some recall for safety |
| False-positive entry rate | ≤ 20 % | entering a non-opportunity is the costlier error |
| Missed-opportunity rate | ≤ 30 % | bounded by the recall target above |
| Appropriate abstention | ≥ 80 % | when evidence is insufficient the correct answer is ABSTAIN, not a forced call |
| Confidence calibration (Brier score) | ≤ 0.20 | a system that is confidently wrong is worse than one that is honestly uncertain |

## 4. Financial performance (paper first; costs included)

| Metric | Threshold | Justification |
|---|---|---|
| Net expectancy | > 0 | positive expected value after fees + slippage |
| Profit factor | ≥ 1.2 | gross profit ≥ 1.2× gross loss over the full experiment |
| Max drawdown | ≤ 5 % | the hard halt in `lab_risk.py` / `paper.py`; a strategy breaching it would have been halted |
| Risk-adjusted return (Sharpe) | ≥ 1.0 | paper returns, annualized, net of costs |
| Transaction costs | included | every PnL must net fees + slippage (already in `paper.py`) |
| Slippage sensitivity | stable at 2× slippage | expectancy must not flip sign when slippage is doubled |
| Consistency | positive expectancy in ≥ 3 market conditions | a result confined to one regime is not competence |

The SAR 1,000 → 1,100 (10 %) experiment is an **experimental objective**, not a readiness gate by
itself; it is judged by the metrics above, not by whether it happens to hit 1,100.

## Current measured state (2026-12-02)

| Dimension | Measured value |
|---|---|
| Tests | 188 pass / 4 skip (private data) |
| Independently validated examinations | 0 |
| Paper trades | 0 |
| Semantic accuracy | `null` |
| Real-money | disabled (policy) |
| Acceptance gates met | 0 / 22 |

## Freeze & evaluation protocol

1. The thresholds above are **frozen**. Any change is a decision recorded in `DECISION_LOG.md`.
2. Before holdout evaluation, record here: the benchmark dataset hashes, the label source and the
   assessor, and the leakage isolation used (`runtime/holdout_guard.py`).
3. The holdout must be excluded from all development; development and examination sets must not
   overlap (no duplicate counting, no future-bar leakage).
4. Future market behavior is recorded separately (`registries/outcomes.jsonl`) and never used to
   rescore the original decision.
