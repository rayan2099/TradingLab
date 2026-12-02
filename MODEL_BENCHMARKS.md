# MODEL_BENCHMARKS.md — TradingLab

> Controlled model-selection evidence. Selection order: **methodological accuracy → reliability →
> cost → latency → operational efficiency.** No unsupported capability claims.

## Policy

- DeepSeek is the principal reasoning/research engine and coordinates specialist components.
- Where DeepSeek lacks a demonstrated capability (e.g. reliable chart vision), a specialist
  component is added and **benchmarked against a defined task**, not assumed.
- A model is adopted only after a controlled experiment with a recorded protocol and result.

## Current engine (as-built, not yet benchmarked)

| Role | Model/config | Evidence |
|---|---|---|
| Reasoning pilot | `deepseek-flash`, non-thinking, JSON mode, `max_tokens 1600`, ≤100 KB/request | `runtime/semantic_v51.py` (V5.1–V5.3 use this) |

V5.1 used `deepseek-flash` non-thinking JSON mode "to reduce prior truncation failures"
(`README_V51.md`). One paid AAPL case was run at V5.3 (5 calls, ~51k tokens) — the only live
model run on record; it concluded no entry and its term-check false-negative was fixed
(`README_V53.md`).

## Benchmarks recorded

| Date | Model | Task | Metric | Result | Status |
|---|---|---|---|---|---|
| 2026-12-02 | (vision model, blind) | B001 chart reading vs human context review | blind-vs-context disagreement rate | **timeframe 15/20 (75 %), symbol 9/20 (45 %), any disagreement 16/20 (80 %)** | PRELIMINARY (decisions `pending`) |

The first measured signal is a **vision disagreement rate**, not a scored semantic accuracy: in
`v04_adjudication.json` (20 B001 cases), the blind vision review disagrees with the human context
review on the timeframe in 75 % of cases and on the symbol in 45 %. This is a concrete, reproducible
measurement (`scripts/score_adjudication.py`) and directly supports the §8 conclusion that **blind
chart vision is not yet reliable** — timeframe/symbol must be verified deterministically or by the
operator, not taken from a blind model reading.

Semantic accuracy (zone/pattern/decision against frozen labels) is still `null`: all 20 decisions are
`pending`, no `approved_review` exists, so no scored benchmark is available yet.

## Benchmark protocol (to be used for each adoption decision)

1. Define the task (e.g. zone classification, obstruction classification, gate rationale in Arabic).
2. Fix a labelled dev set (disjoint from any holdout) with leakage isolation.
3. Run the candidate model(s) with identical, frozen prompts/contract.
4. Score against labels; record errors, latency, tokens, cost.
5. Record the result here; accept/reject on evidence.

## Candidate tasks (queued)

- DeepSeek vs alternatives on: structured knowledge extraction (§4 mission), gate qualification,
  Arabic rationale correctness, error analysis, code generation.
- Vision: chart reconstruction / candle+zone reading accuracy (specialist + deterministic cross-check).
