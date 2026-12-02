# METHODOLOGY_INTEGRITY_POLICY.md — TradingLab

> Abu Abdullah's methodology is the **exclusive methodological authority**. Open-source software may
> provide infrastructure (rendering, vector search, browser automation, agent orchestration, data),
> but no external framework may silently introduce its own trading strategies, analytical assumptions,
> signal definitions, or thresholds. This policy is enforced by regression tests, not only by review.

## 1. Authority boundary

- **Authoritative source of trading knowledge:** the teacher's lesson transcripts, X posts,
  teacher-confirmed chart examples, and the derived `COURSE_RULE_REGISTRY` + `runtime/glossary.py` +
  `runtime/learning.py`.
- **External libraries are infrastructure only.** TradingAgents, LangGraph, Qdrant, browser-use,
  Playwright, Lightweight-Charts and the like may supply plumbing; their own "buy/sell" heuristics,
  indicators, risk models, or prompt-built trading advice are **not** adopted.

## 2. Non-negotiable invariants (regression-tested)

1. **Every gate state and decision must trace to a teacher rule** (`rule id`), via evidence, not via
   an external library's default.
2. **Deterministic layer owns numerical/geometric facts.** No external framework may override
   `methodology_v12` / `chart_v53` geometry or `volume_rank`.
3. **Thresholds come only from the teacher** (e.g. buying candle 1 %/3 %/10 % by timeframe; volume
   judged by eye, not a fixed multiplier).
4. **Fail-closed stays fail-closed.** An external framework must never turn an UNKNOWN gate into a
   SUPPORTED signal, or authorize an order.
5. **Real-money execution stays disabled** until independent validation + owner authorization.

## 3. Integration review checklist (every external dependency)

Before any external component is used in a methodology path:
- [ ] What does it compute/decide? (infrastructure vs. trading opinion)
- [ ] Does it alter a rule, threshold, or gate state?
- [ ] Does its output feed the deterministic layer or bypass it?
- [ ] Is there a methodological regression test that fails if it overrides a teacher rule?
- [ ] Is the dependency pinned and its license compatible with the market-data / platform terms?

## 4. Enforcement

- `runtime/test_*.py` regression tests assert the invariants (e.g. the deterministic engine's 51
  SUPPORTED / 51 UNKNOWN per symbol, the 47-rule registry integrity, the entailment fail-closed path).
- Any integration PR that changes a threshold, rule, or gate state must add/adjust a regression test
  demonstrating the teacher rule still holds.
- The benchmark reference labels (`registries/*_reference_labels.json`) are formed only from teacher
  evidence — never from the model or from external libraries — and remain the ground truth for
  accuracy.
