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
- **Pilot A01 Executed (`2026-12-07`, Antigravity Role B / `gemini-4-hydrogen-tiered-xhigh`, `$0.00` external API spend):**
  - Executed via host-mediated file exchange (`core/role_b_file_exchange.py`) inside `role_b_workspace` (`2518cb4a-2739-49b2-ab8f-4bbedbb7c026`) after passing Task 3 synthetic verification (`ok: true`, unshortlisted `US:EEE`, unauthorized/stale rejections & `1s` timeout recovery, `security_passed: true`).
  - **Part A (`6` unseen cases `A01-CASE-01..06`, `DEVELOPMENTAL_UNSEEN_SCREENING`, deterministic control labels):** **FAILED qualification (`qualified: false`).** `entailment_rate = 1.0`, `negative_trap_false_positives = 0`, **`gated_accuracy = 0.3333` (`2/6`)**, `abstain_recall_on_ambiguous = 0.0` (`0/2`), `valid_opportunity_recall = 0.0` (`0/2`), `mean_latency_seconds = 235.427s`, `security_passed: true` on `6/6` (`0` violations). Role B output `NO_TRADE` on `6/6` cases, conflating extreme-width `ABSTAIN` cases with `NO_TRADE` and rejecting `A01-CASE-06` where visual/price inspection caught `PAT-FAKEY-1` (`observed_low=698.01`) forming strictly above `BZ-1.hi` (`690.0`, `htf_retested=false`).
  - **Part B (`3` causal replay sessions `session_1..3`):** `0` false-positive trades on `zero_qualified_control` (`session_2`/`3`) and `0` trades on `session_1` (`2` deterministic qualified controls, `72/72` bars, `6` wakeups capped by `13:15 ET`). `session_3` completed `72/72` bars cleanly (`5` wakeups, `0` proposals); `session_2` completed `12` bars before aborting at `360s` timeout on a `30`-action batch. Security passed (`0` violations) across all turns. Independent human/teacher labels remain **`0` (`Holdout evaluations = 0`)**.
- **Offline teacher-grounded fixture audit:** `research/SEMANTIC_TEST_CASES_V08.json` (25 cases, 100% valid rule IDs against `COURSE_RULE_REGISTRY_V08.json`) and `registries/b001_reference_labels.json` (20 labels) verified intact (`core/qualification_scorer.evaluate_offline_semantic_suite`). Zero AI-generated or deterministic self-labels are recorded as teacher-verified.
- **Pilot A02 Executed (`2026-12-08`, Antigravity Role B / `gemini-4-hydrogen-tiered-xhigh`, `$0.00` external API spend):**
  - Executed via `scripts/prepare_pilot_a02.py` + `scripts/run_pilot_a02.py` after fixing pre-breakout `ltf_bars[-8:]` chronology in `core/deterministic_engine.py`, fixing non-fabricated gap preservation (`discontinuities`) in `core/pilot_a01.py`, excluding `60` prior+A01 symbols & `4` disputed pattern cases, and proving calibration on synthetic dev cases (`DEV-CALIB-ENTER` -> `ENTER`, `DEV-CALIB-ABSTAIN` -> `ABSTAIN`).
  - **Part A (`6` fresh unseen cases `A02-CASE-01..06`, `DEVELOPMENTAL_UNSEEN_SCREENING`, `0` timeouts, `6/6` `security_passed: true`):** Raw accuracy **`6/6` (`100.0%`)** across `ENTER`, `NO_TRADE`, and `ABSTAIN` (`974,206` in+cache = `453,000` in + `521,206` cache; `157,190` out; `104.134s` mean latency), **FAILED qualification (`qualified: false`, `ERR-021`)** because omitting the 11-key JSON schema skeleton in the compressed prompt caused nested type/key mismatches (`entailment_rate = 0.0`, `gated_accuracy = 0.6667`, `abstain_recall_on_ambiguous = 1.0`, `negative_trap_false_positives = 0`, `valid_opportunity_recall = 0.0`).
  - **Part B (`2` fresh sessions, `0` false proposals, `0` security violations):** `session_1` (`2026-09-23`, `1` control at `15:30 ET`) covered `24` bars / `4` of `5` wakeups (`57.14%` hourly coverage, `3,038,744` in+cache + `264,678` out, `internal_qualified_investigated = 0` / `uninvestigated = 1`) before `240s` timeout on stale response files at `wk 4 R2`. `session_2` (`2026-08-05`, `0`-setup control, stale files purged) completed `6/6` wakeups (`36` bars, `71.43%` hourly coverage, `0` timeouts, `0` false proposals) before halting at `wk 6` (`13:00 ET`) on the `3,600,000` post-consumption stopping threshold (`4,025,960 >= 3,600,000`, `364,224` out). No Pilot A03 started.
- **Pilot A02 Offline Normalized Diagnostic & Targeted Remediation (`2026-12-08`, `$0.00`):** Official frozen A02 verdict remains **`FAILED` (`qualified: false`)**. Separate offline lossless schema normalization (`--diagnostic-normalized-a02`, without weakening validator/entailment or modifying frozen submissions) recovered `5/6` (`entailment_rate = 0.8333`, `gated_accuracy = 1.0`, `valid_recall = 1.0`) while honestly retaining fail on unstructured `A02-CASE-02` (`diagnostic_qualified_under_thresholds = false`). See `docs/A02_FINAL_VERDICT_REMEDIATION_REPORT.md` & `docs/OWNER_ADJUDICATION_ARABIC.md`. Independent teacher-certified labels remain **`0` (`Holdout evaluations = 0`)**.

- **Alt-model development gate (`2026-12-08`, `claude-sonnet-5-5-medium` in Antigravity, `$0.00`, 3 invocations, synthetic dev cases only):** **FAILED** — decisions 3/3 correct, schema 3/3, entailment 2/3 (ALT-DEV-1, `ERR-023`), all acceptance limits met, 0 security violations, 0 fallbacks. Not a scored examination; A01/A02 verdicts unchanged; `Holdout evaluations = 0`. See `D-110`.

- **ERR-023 offline diagnostic (`2026-12-08`, `D-111`, no inference):** not an examination. Frozen alt-gate files and FAILED verdict unchanged. Engineer-interpreted (not lossless) v2 reading of ALT-DEV-1..3 passes; ALT-DEV-1's ENTER reference depends on an unadjudicated daily bearish engulfing. These three cases are exposed to engineering and cannot serve as future blind cases.

- **Dev validation v2 (`D-112`, prepared 2026-12-08, NOT EXECUTED):** 4 fresh synthetic dev cases (DV2-1..4), contract v2 required, guarded lifecycle. Not a scored examination; `Holdout evaluations = 0`. Procedure: `docs/DEV_VALIDATION_V2_PROCEDURE.md`.

- **Dev validation v2 executed (`D-114`, 2026-12-08, Claude Code harness, `$0.00`):** **FAILED at DV2-1, stopped.** Probe passed; DV2-1 raw/gated NO_TRADE against expected ENTER, entailment pass, output 12,203 > 4,000. DV2-2..4 not run (still unexposed to the model, but now exposed to engineering through this record). Not a scored examination; `Holdout evaluations = 0`. `docs/DEV_VALIDATION_V2_RESULTS.md`.

- **TL-EXAM-009 (`D-120`, 2026-12-08):** Mod-derived repeat-visit question withdrawn. **Not certified**; reference is engine-only, predates `D-117`, and the case was already exposed in developmental exam #1. Registry entry status OPEN.

- **TL-EXAM-008 and 009 (`D-121`, 2026-12-08):** Mod-derived questions are not mandatory (`registries/adjudication_corrections.json`). Neither case is certified. Original records unchanged.
  - History: `D-120` (`9f54e5a`) edited the original registry in place; `D-121` (`6dcef19`) restored it byte for byte. The `D-120` line "Registry entry status OPEN" is superseded.

- **Review cases 01, 02, 04, 05, 06, 08, 09, 12, 14, 15, 16 (`D-122`):** compared with the engine and Sonnet; **exposed, development use only**. The independent labels are an AI opinion, not ground truth; all are V1 negatives.
- `tradinglab-evalset-v1` (`D-124`): 23 cases frozen 2026-12-08, no labels, NOT RUN. Manifest `28fb7e30…`, packet `fa662b81…`.

- **TL-ISSUE-003 live validation (`D-149`, 2026-12-10):** auth `TL-ISSUE-003-LIVE-VALIDATION-20261210-001`, 23 calls, USD 0.26957. Engineering gates passed, live acceptance FAILED (gated ENTER recall 1/7). Exposed, development use only. `artifacts/tl_issue_003_live_validation/`.
- **ATIE-001 (`D-150`):** no live run yet. Offline readiness and a stub-agent real-data smoke run only (`artifacts/atie_001/readiness_real/`), not competence evidence.
- **ATIE-001-LIVE-001 (`D-152`, 2026-12-10):** 30 ticks, 0 trades, USD 0.2079; exposed data, development smoke test only. `artifacts/atie_001_live/ATIE-001-LIVE-001/`.
