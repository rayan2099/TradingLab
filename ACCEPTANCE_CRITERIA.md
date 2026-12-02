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

## Threshold audit (what each number is grounded in)

23 items total. Three grounding classes — **engineering** (mechanical, fixed), **methodological**
(derived from the methodology's structure, fixed), **empirical** (placeholder target; the exact value
is refined only with labelled data, and is never tuned *after* seeing the holdout):

| # | Metric | Class | Grounding |
|---|---|---|---|
| 1 | Investigation completion ≥99 % | engineering | a crash is a defect; near-100 % is expected of deterministic code |
| 2 | Structured-response validity 100 % | engineering | strict JSON contract; a second violation fails closed |
| 3 | Data integrity 100 % | engineering | sha256 chains must verify or the run is invalid |
| 4 | Numerical consistency 100 % | engineering | deterministic arithmetic/geometry is self-checking (entailment) |
| 5 | Navigation reliability ≥99 % | engineering | chart ops must not error on valid input |
| 6 | Entry-model recognition ≥90 % | methodological | pattern geometry is objective (9 patterns coded, registry-sourced) |
| 7 | Citation accuracy ≥95 % | methodological | "reference exists" *and* "reference supports" (entailment) |
| 8 | Zone classification ≥80 % | empirical | expert-subjective; a 95 % bar would be unrealistic |
| 9 | Obstruction classification ≥80 % | empirical | expert-subjective ("is it really an obstruction") |
| 10 | Volume interpretation ≥80 % | empirical | "high/very high" is an expert visual call |
| 11 | Multi-timeframe reasoning ≥75 % | empirical | hardest skill; errors expected while learned |
| 12 | Recall ≥70 % | empirical | fail-closed abstention trades recall for safety |
| 13 | False-positive ≤20 % | empirical | entering a non-opportunity is the costlier error |
| 14 | Missed-opportunity ≤30 % | empirical | bounded by the recall target |
| 15 | Appropriate abstention ≥80 % | empirical | insufficient evidence ⇒ ABSTAIN, not a forced call |
| 16 | Calibration Brier ≤0.20 | empirical | confidently-wrong is worse than honestly-uncertain |
| 17 | Expectancy >0 | empirical | positive edge after costs |
| 18 | Profit factor ≥1.2 | empirical | ≥1.2× gross profit vs loss |
| 19 | Max drawdown ≤5 % | methodological | the hard halt in `lab_risk.py`/`paper.py` |
| 20 | Sharpe ≥1.0 | empirical | risk-adjusted paper return |
| 21 | Costs included | engineering | every PnL nets fees + slippage (`paper.py`) |
| 22 | Slippage stable at 2× | empirical | expectancy must not flip sign at doubled slippage |
| 23 | Consistency in ≥3 regimes | empirical | one regime is not competence |

**The engineering and methodological numbers are fixed.** The empirical numbers are *starting targets*
— they may move only with an explicit `DECISION_LOG.md` entry and, crucially, only before the holdout
is evaluated, never after seeing its results.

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
