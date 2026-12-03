# COMPETENCE_MATRIX.md — TradingLab

> Measurable competence profile per methodological concept across the L1–L7 ladder. Measured
> values come from the controlled probes (`scripts/root_cause.py`) and the blind benchmark
> (`scripts/run_benchmark.py`); unmeasured levels are left empty, never guessed.

## The ladder

- **L1 Knowledge** — can explain the concept correctly (no chart).
- **L2 Recognition** — can identify it when explicitly asked to look for it.
- **L3 Discrimination** — can distinguish valid from invalid/deceptive examples.
- **L4 Independent discovery** — can identify it without being told what to look for.
- **L5 Contextual application** — significance within the overall market structure.
- **L6 Generalization** — applies correctly to previously unseen charts.
- **L7 Trading integration** — combines it with other conditions to qualify an opportunity.

## Measured profile (2026-12-02)

| Concept | L1 | L2 | L3 | L4 | L5 | L6 | L7 | Method |
|---|---|---|---|---|---|---|---|---|
| gap candle | ✅ 100 % | ⚠️ ~50 % | — | ❌ 0 % | — | — | — | A/B/E probes + blind |
| volume candle (close above/below) | ✅ | ⚠️ | — | ❌ | — | — | — | same |
| engulfing | ✅ | ⚠️ | — | ❌ | — | — | — | same |
| zone (positivity achieved, not entry) | ✅ | ⚠️ | — | ❌ | — | — | — | same |
| shooting star | ✅ | ⚠️ | — | ❌ | — | — | — | same |

**Aggregate (measured 2026-12-02, semantic):** L1 ≈ 53 %, L2 ≈ 6 % (perception), **L3 = 100 %** (discrimination with deterministic facts, 8/8), L4 ≈ 6 % (blind vision) / 93 % (Config E facts); **L5 = 50 %** (contextual significance, 3/6; abstain-vs-negative boundary is the weak spot); L6/L7 unmeasured.

## Root-cause summary (drives the fix)

The model **knows** (L1) and **applies when told** (C probe 100 %), but **cannot retrieve** the
right rule (33 %) and **cannot decide what to investigate** (17 %). Therefore L4 (independent
discovery) is the broken rung, caused by missing *investigation* + *retrieval* scaffolding — which
`runtime/learning.py` now supplies (ordered checklist + feature→concept index).

## How each level is measured (so it is reproducible)

- **L1/L2**: prompt the model to explain the concept / to find it on a chart with the concept named.
- **L3**: present a balanced set of valid and deceptive examples; score discrimination.
- **L4**: blind examination — no rule named (the benchmark).
- **L5**: present a full multi-timeframe structure; score the significance conclusion.
- **L6**: apply a concept to a chart from the frozen, previously-unseen set.
- **L7**: a paper trade must require the concept plus zone/obstruction/volume conditions.

Every measured value is recorded with the script + case ids; no level is filled without a run.
