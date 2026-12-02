# DECISION_LOG.md — TradingLab

> Important architectural/technical decisions, rationale, alternatives considered, evidence.
> Append-only; newest first.

## 2026-12-02 — take-over session

### D-001 · Establish `deepseek/baseline` from V5.3, not from `main` or `codex`
- **Decision:** the working branch is based on `claude/v53-chart-tools-arabic` (latest reasoning
  engine), with the `codex` knowledge-extraction layer restored on top.
- **Rationale:** `main` is only the Phase 1 Freqtrade lab; the mission's "V5.1 reasoning engine"
  actually lives in the V5.2/V5.3 `runtime/`. The codex `research/` layer is the evidence trail the
  mission requires preserved. Neither workstream is merged; both must coexist.
- **Alternatives:** (a) build on `main` — loses the engine; (b) build on `codex` only — loses the
  V5.2/V5.3 recovery; (c) wait for a human merge decision — blocks all progress.
- **Evidence:** branch/PR topology and file diffs inspected (`git ls-tree`, `git merge-base`).

### D-002 · Restore `research/` + `docs/CANDLES_VOLUME_RULES.md` onto the baseline
- **Decision:** restore the codex extraction artifacts into the working branch.
- **Rationale:** the mission mandates preserving valuable existing work and traceable rule sources;
  `runtime/terms_v53.py` cites `docs/CANDLES_VOLUME_RULES.md` which the V5.3 branch had deleted
  (broken reference). The two registries are byte-identical, so no semantic drift is introduced.
- **Evidence:** `git checkout origin/codex/… -- research/ docs/CANDLES_VOLUME_RULES.md`; `cmp` shows
  registries byte-identical.

### D-003 · Deterministic-first evidence contract (target architecture)
- **Decision:** keep the deterministic/AI split already present in V5.x; add an **entailment
  checker** so a model's gate claim is verified to be *supported by* the cited deterministic
  evidence (not merely that the ref exists).
- **Rationale:** V5.1 failures F4/F5 and open-issue #1 ("existence, not entailment") are the
  highest-value, fully-unblocked repairs; arithmetic/geometry must be replayable and testable.
- **Alternatives:** rely on the model to self-verify (already proven insufficient); wait for labels
  (blocked on private data).
- **Evidence:** `runtime/README_V52.md` open issues; `semantic_v51.validate()` source.

### D-004 · Durable-docs layout at repo root; reuse `docs/RISK_POLICY.md`
- **Decision:** mission-listed durable docs live at repo root; risk limits stay authoritative in
  `docs/RISK_POLICY.md` + `user_data/strategies/lab_risk.py` (not duplicated).
- **Rationale:** "reuse existing equivalent documents rather than creating unnecessary duplicates."

## Decisions deferred

- Reconcile `research/` ↔ `runtime/` into a single tree and assign ownership of the duplicated
  registry (A5). Deferred until after the baseline is reviewed.
- Any live model run (no key in this environment) and any paper/live execution (policy).
