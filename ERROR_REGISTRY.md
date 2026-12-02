# ERROR_REGISTRY.md — TradingLab

> Structured record of meaningful failures and their corrective actions. One entry per failure.
> Classification taxonomy → corrective layer:
> `knowledge-base` · `visual-perception` · `numerical-verification` · `context-retrieval` ·
> `reasoning` · `investigation-orchestration` · `risk-management` · `data-acquisition` · `software`.

> **Machine-readable store:** `registries/errors.jsonl`, written and validated by
> `runtime/registry.py` (the layer/status taxonomy above is enforced in code). See
> `registries/README.md`.

## Entry format

```yaml
- id: ERR-<nnn>
  failure: <one-line description>
  root_cause: <analysis>
  layer: <taxonomy above>
  evidence: <trace/commit/test>
  correction: <what was changed>
  status: PROPOSED | IMPLEMENTED | TESTED | VALIDATED | REJECTED
```

---

## ERR-001..005 — the five V5.1 reasoning-pilot failures (documented + regression-tested)

Source: `runtime/README_V52.md`, `runtime/fixtures/v51_traces.json`, `runtime/test_v52.py`.

- **ERR-001** `layer: investigation-orchestration`
  - failure: model repeated `inspect 15` → `ValueError('repeated inspection')` ended the case (4/6).
  - root_cause: the request did not tell the model what it had already inspected or that it must conclude.
  - correction: per-request `state` (round, rounds-left, inspected/allowed frames, action history, `must_conclude`); `REPEATED_INSPECTION` code; only `conclude` allowed on final round.
  - status: TESTED (`test_v52.F1RepeatedInspection`).

- **ERR-002** `layer: software` (strict contract + no repair path)
  - failure: conclusion carried extra keys `decision`/`no_orders` → `ValueError('invalid conclusion')` (1/6).
  - root_cause: strict `set(answer)=={action,gates}` with no repair; contract examples incomplete.
  - correction: complete JSON contract; one bounded repair naming exact extra keys; second violation → `REPAIR_EXHAUSTED`. Contract stays strict (no silent metadata acceptance).
  - status: TESTED (`test_v52.F2ExtraTopLevelKeys`).

- **ERR-003** `layer: software` (diagnostics)
  - failure: only `type(e).__name__` saved → error message lost.
  - root_cause: bare exception-name serialization in `semantic_v51.investigate`.
  - correction: `diagnostics[]` records code, full message, stage, round, call index, ≤600-char reply excerpt, finish reason, usage.
  - status: TESTED (`test_v52.F3ErrorsKeepMessages`).

- **ERR-004** `layer: reasoning`
  - failure: `side='sell'` only for `engulf_bear`, otherwise `buy` — wrong for any non-bull/bear pattern.
  - root_cause: hardcoded default direction instead of deriving from the pattern's own candles.
  - correction: `derive_side()` from the pattern's completed candles; `None`/UNKNOWN when ambiguous; no directional evidence collected when unknown.
  - status: TESTED (`test_v52.F4AmbiguousDirection`).

- **ERR-005** `layer: context-retrieval` (payload size)
  - failure: every call carried all 47 rules + up to 393 opposing pivots (oversized, expensive).
  - root_cause: no rule relevance selection, no evidence pagination.
  - correction: 20 rules mapped to gates with provenance; pivots merged across timeframes at equal price; obstructions sorted nearest-first; 8/page with `omitted` counts + `expand`; bars as columns; evidence fingerprint `evidence_archive_sha256`.
  - status: TESTED (`test_v52.F5OversizedPayload`).

---

## Open failure classes (not yet fixed — see `README_V52.md` "What this does not fix")

- **ERR-006** `layer: numerical-verification` — evidence validator checks references *exist*, not that they *support* the claim.
  - correction: `runtime/entail.py` — deterministic entailment checker. A definitive (SUPPORTED/REJECTED) gate claim is verified against the cited deterministic evidence; `overclaim`/`contradicts` fail closed, `unverifiable` marks expert-only claims (zone identity, volume classification) so they are never counted as validated. Wired into `semantic_v53.investigate` (`entailment` + `entailment_validation` on every proposal).
  - status: TESTED (24 tests in `test_entail.py`; full suite 129 pass / 4 skip).
- **ERR-007** `layer: context-retrieval` — rule relevance is a fixed engineering map, not expert retrieval.
  - correction: `relevant_rule_ids(c, side, gates)` is now evidence-grounded — a rule is included only when the deterministic gate evidence exhibits its applicability condition. Expert volume rules (which need a "volume candle" the engine doesn't identify) are no longer sent speculatively.
  - status: TESTED (7 tests in `test_evidence.py`; full suite 183 pass / 4 skip). Source-document corpus retrieval remains open.
- **ERR-008** `layer: investigation-orchestration` — candidate selection is the deterministic engine's first candidate (2/symbol), not autonomous scanning.
  - correction: `Investigator.decide` (V5.1/V5.2/V5.3) now iterates to the next uninvestigated candidate (`next(... not in seen ...)`) instead of stalling on `candidates[0]`. Pattern coverage expanded to 9 patterns (B3).
  - status: TESTED (1 test in `test_v52.py`; full suite 188 pass / 4 skip). Methodology-aware ranking remains an explicitly-deferred engineering policy.
- **ERR-009** `layer: reasoning` — obstruction "nearest-first" is a heuristic, not a validated clearance algorithm. status: PROPOSED.
- **ERR-010** `layer: knowledge-base` — no independent labels → semantic accuracy `null`; no rule empirically validated. status: BLOCKED (needs owner holdouts, C2).
