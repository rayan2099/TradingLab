# EXAMINATION_REGISTRY.md — TradingLab

> Canonical record of chart examinations. **0 examinations recorded as of 2026-12-02.**
> Every entry is one distinct, valid case. An examination is *not* a success merely because the
> system completed it — it must be independently assessed.

> **Machine-readable store:** `registries/examinations.jsonl` (+ `registries/outcomes.jsonl` for
> later behavior), written and validated by `runtime/registry.py` (unique ids, required fields,
> future-behavior separation, duplicate rejection, sha256 chain, optional holdout guard). See
> `registries/README.md`. The table below is the human view; the JSONL is the source of truth.

## Per-examination fields (required)

```yaml
- exam_id: EX-<nnn>            # unique, never reused
  instrument: <symbol>
  timeframe: <list>
  decision_cutoff: <ISO datetime>   # historical cutoff; no future bars
  chart_evidence: <hash/path/ref>   # never commit private data; use sha256
  rules_invoked: [<rule ids>]
  system_observations: <structured>
  investigation_sequence: <ordered actions>
  decision: ABSTAIN | PROPOSAL | <other>
  confidence: <0..1 or null>
  independent_reference: <label + assessor + provenance>
  agreement: MATCH | MISMATCH | UNLABELED
  errors: [<ERR-ids or free text>]
  later_market_behavior: <recorded separately, never used to rescore this decision>
  corrective_action: <or null>
  leakage_check: <batch/holdout status>
```

## Rules

1. Future market behavior is recorded **separately** and never used retroactively to score the
   original methodological decision.
2. No duplicate counting; no contamination between development and examination datasets
   (`runtime/holdout_guard.py`).
3. Batches of ~50. Diagnostic benchmark first (30–50 independently labelled cases), then expand
   toward ≥ 1,000.
4. Independent labels come from the owner's holdouts (B001/B002/B003) — currently **BLOCKED**
   (private, on owner's machine).

## Summary counters

| Metric | Count |
|---|---|
| Examinations recorded | 0 |
| Independently labelled | 0 |
| Validated successes | 0 |
| Holdout evaluations | 0 |

## 2026-12-07 — Offline Examination & Qualification Staging ($0.00 spend)

- **Staged exam pool (`TL-L003-RESET`):** 30 pre-Period-B unique-symbol RTH cases (`8` `ENTER`, `13` `NO_TRADE`, `9` `ABSTAIN` under updated V1 engineering control) shuffled (`seed=20261207`) under opaque IDs `TL-EXAM-001..TL-EXAM-030` (excluding all 6 V1 audit symbols `AAPL, AMD, GOOGL, META, MSFT, TSLA` and `365` external JSON manifests; SHA-256 digests frozen across `40` files in `frozen_input_checksums.json`, blinded `teacher_adjudication_sheet.csv`) under `~/TradingLab_Data/benchmarks/TL-L003-RESET/v1_audit_deliverables/ai_qualification_prep/`. Unresolved ambiguous subset (`5` cases, `9` questions) preserved separately in `registries/unresolved_adjudication_registry.json`.
- **Developmental AI Examination #1 (`2026-12-07`, `deepseek-flash`):** Executed (`40/40` requests: `2` preflight + `30` scored exam + `8` retries; `$0.1404006` conservative Peak ledger / `$0.058077` off-peak cache-aware). **FAILED qualification (`7/10` scorecards failed; `30/30` primary truncated at `max_tokens=1,200` `finish_reason='length'`, `0/30` parsed decisions).** Classified strictly as developmental failure; certified independent human/teacher labels remain **0** (`Holdout evaluations = 0`, `Independently labelled = 0`).
- **Pilot A01 Staged (`2026-12-07`, Antigravity Role B, halted at Task 1 gate):** Independently blind-selected `6` opaque Part A cases (`A01-CASE-01..06`, `28` read-only files under `~/TradingLab_Data/role_b_pilot/role_b_workspace/inputs/part_a`, manifest SHA-256 `aa5f7b90...`) + `3` shuffled Part B causal replay sessions (`6` disjoint untouched symbols each, `2` zero-qualified controls) strictly excluding `AAPL, AMD, GOOGL, META, MSFT, TSLA`, `TL-EXAM-001..030`, `B002`/`B003`, and `Period B`. Classified strictly as `DEVELOPMENTAL_UNSEEN_SCREENING` (`independent_teacher_certified = false`; blinded `part_a_adjudication_sheet.csv` ready in `owner_sealed/`). **HALTED AT TASK 1 GATE (`D-104`, `ERR-018`):** native Antigravity tool probe (`3efc323b-c0dd-46aa-ad2f-4874c04a15f8`) showed non-workspace `read_file`, unsandboxed `run_command`, and `invoke_subagent` remain permitted on host settings; **0 scored Pilot A01 cases executed.**
- **Offline teacher-grounded fixture audit:** `research/SEMANTIC_TEST_CASES_V08.json` (25 cases, 100% valid rule IDs against `COURSE_RULE_REGISTRY_V08.json`) and `registries/b001_reference_labels.json` (20 labels) verified intact (`core/qualification_scorer.evaluate_offline_semantic_suite`). Zero AI-generated or deterministic self-labels are recorded as teacher-verified.
