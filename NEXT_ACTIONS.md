# NEXT_ACTIONS.md — TradingLab roadmap

> Prioritized, dependency-aware execution plan. Re-evaluated every session.
> Status labels: IMPLEMENTED · TESTED · INDEPENDENTLY VALIDATED · FAILED · UNVERIFIED · BLOCKED.

---

## Phase A — Baseline & continuity (current)

| # | Action | Depends on | Status |
|---|---|---|---|
| A1 | Verify environment, repo, branches, PRs, durable state | — | IMPLEMENTED (see `CURRENT_STATE.md`) |
| A2 | Reproduce/characterize V5.1 failures | A1 | TESTED — 105 tests pass; 4 skip; exact replay **BLOCKED** on private `proposals*.json` |
| A3 | Restore `research/` + `docs/CANDLES_VOLUME_RULES.md` | A1 | IMPLEMENTED |
| A4 | Durable docs (this set) | A1–A3 | IN PROGRESS |
| A5 | Reconcile `research/` ↔ `runtime/` into one coherent tree; document ownership of the duplicated registry | A3 | pending |
| A6 | Open PR for the baseline (from `deepseek/baseline`) | A4–A5 | pending |

## Phase B — Repair the evidence contract (highest-priority technical work)

| # | Action | Depends on | Status |
|---|---|---|---|
| B1 | Entailment checker: verify a gate claim (zone/obstruction/volume/entry) is *supported by* the cited deterministic evidence, not merely that the ref exists | A5 | IMPLEMENTED + TESTED (`runtime/entail.py`, `runtime/test_entail.py`) |
| B2 | Wire entailment into `semantic_v53.py` validation (record `entailment`/`entailment_validation`; fail-closed flags `overclaim`/`contradicts`) | B1 | IMPLEMENTED + TESTED (129 pass / 4 skip) |
| B3 | Expand deterministic pattern/candle detection beyond engulf/inside/fakey/failed-bear, driven **only** by registry `condition` fields + `docs/CANDLES_VOLUME_RULES.md` | A5 | **DONE** — `derive_side` + `qualification_v52.evaluate` handle `above_sell`/`below_buy`/`broken_buy`/`false_break`/`false_breakout`; `detect_candle_patterns` + `detect_false_breaks` wired into scan behind the `extended_scan` flag (default off → replay reproducibility preserved). 25 tests. Remaining gaps (not fabricated): pin/shooting/doji (fuzzy thresholds), volume.above/below (needs a "volume candle"), RSI divergence |
| B4 | Autonomous candidate selection (scan all timeframes, rank by methodology-relevant criteria) replacing first-candidate-only | B3 | **DONE (iteration)** — `Investigator.decide` (V5.1/V5.2/V5.3) now falls through to the next uninvestigated candidate instead of stalling on `candidates[0]`. Methodology-aware ranking remains **deferred** (the current rank is an explicitly documented engineering policy, not an expert qualification) |

## Phase C — Knowledge retrieval & semantic validation

| # | Action | Depends on | Status |
|---|---|---|---|
| C1 | Evidence-grounded rule retrieval replacing the fixed 20-rule map | A5 | **DONE** — `relevant_rule_ids(c, side, gates)` includes a rule only when the deterministic gate evidence exhibits its condition (obstruction rules only with references; prior-low/high only with a matching contact; only `volume.definition` among volume rules). 7 tests in `test_evidence.py`. Source-document corpus retrieval (over `docs/CANDLES_VOLUME_RULES.md` + teacher/mod KBs) remains open |
| C2 | Independent label acquisition for the diagnostic benchmark (30–50 cases) | owner data | **BLOCKED** on private holdouts |
| C3 | First semantic-accuracy measurement | C1, C2 | BLOCKED |

## Phase D — Vision & platform

| # | Action | Depends on | Status |
|---|---|---|---|
| D1 | `perception/` component: chart image → deterministic reconstruction + cross-check | C2 (labels) | BLOCKED on data |
| D2 | TradingView / platform navigation integration (licensing + access verified) | D1 | BLOCKED |

## Phase E — Execution & examination

| # | Action | Depends on | Status |
|---|---|---|---|
| E1 | Paper-execution simulator (fills, fees, slippage, sizing, risk halt) | B2 | **DONE** — `runtime/paper.py` (+ 11 tests) mirrors lab_risk (1% risk/trade, 0.3% fee buffer, 5% latched halt, spot/long only). Not yet wired to a live engine run |
| E2 | `examination/` harness + `EXAMINATION_REGISTRY.md`/`ERROR_REGISTRY.md` tooling | A5 | **DONE** — `runtime/registry.py` (store) + `runtime/examine.py` (on-case runner: evaluate → optional model → entailment → registry record). 3 tests in `test_examine.py`. The batch runner over many candidates still pending |
| E3 | 1,000-case program (batches of ~50) with leakage isolation | C2, E1, E2 | BLOCKED on data |

## Phase F — Validation & financial experiment

| # | Action | Depends on | Status |
|---|---|---|---|
| F1 | Define + freeze quantitative acceptance thresholds (before holdout) | C2 | **DONE** — 22 justified thresholds frozen in `ACCEPTANCE_CRITERIA.md` (engineering / methodology / judgment / financial). Measurement still blocked on labels |
| F2 | Paper replication of the SAR 1,000 → 1,100 objective with full cost model | E1, F1 | pending |
| F3 | Readiness evidence + owner authorization for live | F1–F2 | BLOCKED by policy until validated |

---

## Immediate next executable steps (this session and the next)

1. Finish A4/A5 (docs + reconciliation note) and commit (A6).
2. **B1** — write `verification/entail.py` + tests over synthetic fixtures; this is the first
   substantive repair that is fully unblocked (no API keys, no private data).
3. B2 — integrate into the V5.3 validator with fail-closed behavior.

## Blocker register (exact, with what can continue independently)

- **No `DEEPSEEK_API_KEY`** → live reasoning calls impossible here. *Continue:* all mocked
  replay, contract/controller work, deterministic components, docs.
- **No Alpaca keys / private datasets** → live + full-data replay impossible here. *Continue:*
  synthetic-fixture tests; exact V5.1 replay deferred to owner machine.
- **No private research corpus** (X/Telegram/sqlite/holdouts) → labels and real knowledge
  extraction impossible here. *Continue:* registry/rules already committed; retrieval/entailment
  engineering against those.
- **No real-money authorization** → paper/real execution out of scope now. *Continue:* risk and
  paper-fill simulator design.
