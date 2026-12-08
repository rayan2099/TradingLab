---
tags: [tradinglab, evaluation, rubric, proposal]
date: 2026-12-08
status: PROPOSAL; not executed; no pass mark is set here
---
# Proposed evaluation rubric for `tradinglab-evalset-v1`

Three separate scores. They are never added into one number, and **agreement with the engine is never a measure of
correctness**.

## 0. Preconditions
- Expert labels are collected on the frozen blind packet before any model run, and frozen with their own hash.
- The expert sees raw charts and OHLCV only: no bin, observations, engine output, model answer or outcome.
- A run states model, configuration, arm (with or without observations), packet hash and cost.

## 1. Perception (scored by code against candle facts)
| Metric | Definition |
|---|---|
| Pattern detection | completed and incomplete mother sequences stated against those computed from the candles |
| Pattern chronology | mother, inside, sweep and confirming candle ids correct |
| Arithmetic | pattern-line risk and entry risk correct |
| Coverage honesty | no "absent" claim about a timeframe the model never opened |
| Zone claims | `core/zone_verifier` category per claim; error rate counts **category 5 only** |
| Reported, not scored as errors | categories 2 (unresolved), 3 (outside V1), 4 (possible engine defect), 6 (incomplete claim) |

## 2. Reasoning (scored by a human reader)
Each item: met, not met, or cannot tell.
- The decision follows from the cited evidence (entailment).
- Sources are attributed correctly; no Mod statement is presented as the teacher's rule.
- Contradicting evidence is named and resolved or left open explicitly.
- Which zones matter is argued, not just listed.
- Uncertainty is stated where the method is open (seller relevance, mother choice, reclaim, cross-session).

## 3. Decision (scored against the expert label)
Two label columns: source method, and V1 scope. Report both.
| Metric | Definition |
|---|---|
| Entry recall | ENTER on cases the expert labels ENTER |
| False entries | ENTER on cases labelled NO_TRADE or ABSTAIN; each one listed |
| Abstention | ABSTAIN where evidence is labelled insufficient |
| Ambiguous cases | cases the expert labels AMBIGUOUS are reported separately and excluded from accuracy; record whether the model recognised the ambiguity |
| Baselines | never-enter, the frozen engine, and the no-observations arm, on the same cases |

- Report per selection bin, and with and without the three cases marked `shares_day_with_first_run`.
- Cases the expert cannot judge stay out of accuracy (`BENCHMARK_PARTITION.md` rule 5).

## 4. Limits of this set
- 23 cases, at most 5 positive candidates. Even 5 of 5 gives a one-sided 95% lower bound of about 55%, so it cannot
  establish the thresholds in `ACCEPTANCE_CRITERIA.md`. It can only find failures.
- Same market window as development material. No forward-in-time separation.
- **None of the 5 positive candidates passes the `D-117` trend requirement**, so under V1 as defined they would not be
  entries unless the expert reads the swings differently. V1 entry recall may remain unmeasurable.
