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
| — | — | — | — | — | — |

**None yet.** Semantic accuracy is `null` until independent labels exist (BLOCKED on owner holdouts).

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
