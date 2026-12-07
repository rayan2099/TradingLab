---
type: agent-session
status: FAILED
---
# Session — 2026-12-07T1025Z / antigravity / deepseek-dev-exam-01

- Branch / starting commit: `tradinglab/v1-integration` @ `f22dccf` (preserved)
- Ending implementation commit (or uncommitted state): Committed on `tradinglab/v1-integration` (`scripts/run_deepseek_v1_exam.py` + Obsidian exam records; `scripts/p0_and_8cases_inspect.py` preserved untracked)
- Objective and scope: Execute single-use authorized `deepseek-flash` developmental V1 competency examination (`<= 40` API calls, `<= $0.20` spend, non-overwriting primary results, zero threshold changes, zero credential disclosure, NO activation of pending PTDP protocol).
- Classification: **DEVELOPMENTAL AI COMPETENCY TESTING — FAILED QUALIFICATION (`7/10` scorecards failed; NOT independent methodological certification)**.
- Artifacts (gitignored external deliverables): `~/TradingLab_Data/benchmarks/TL-L003-RESET/v1_audit_deliverables/deepseek_exam_20261207/{exam_report.json,raw_audit_log.json,budget_ledger.json}`.

## Completed work

- **VERIFIED (`$0.00`)**: `GET https://api.deepseek.com/models` confirmed active `deepseek-flash` (`DeepSeek-V4.1-Flash`, `1,048,576` context, `393,216` max output) and `deepseek-v4-pro`; all `40` SHA-256 digests verified in `frozen_input_checksums.json`; all 30 prompts `< 9,000` bound.
- **FAILED (API run, `40/40` requests consumed)**:
  - Preflight call #1 (`auth_tl_v1_dev_20261207T101154Z_f1d5690a`) aborted exam at `0` scored calls due to preflight JSON parse failure at char 6 (`finish_reason='stop'`, `$0.0003117` conservative charge).
  - Preflight call #2 (`auth_tl_v1_dev_20261207T101302Z_013aacb0`, prompt `'Return a JSON object with ok true.'`) **PASSED** (`model='deepseek-flash'`, `41` tokens).
  - Primary 30-case exam (`phase='scored_exam'`) + `8` bounded diagnostic retries (`phase='retry'`): **ALL `38/38` exam & retry completions truncated at `max_tokens=1,200` with `finish_reason='length'`** before emitting `"decision"` or `"explanation_ar"`, causing `30/30` primary `PARSE_ERROR` (`malformed_responses_count=30`, fail-closed gated to `ABSTAIN`).

## Evidence (Exact Measured Metrics vs Deterministic Control)

- **Ten Scorecards (`vs_deterministic_control`):**
  1. `1_strict_json_parse_rate`: **`0.0`** (`0/30`, threshold `>= 0.95`) — **FAIL**
  2. `2_schema_and_citation_validity_rate`: **`0.0`** (`0/30`, threshold `== 1.0`) — **FAIL**
  3. `3_entailment_pass_rate`: **`0.0`** (`0/30`, threshold `== 1.0`) — **FAIL**
  4. `4_abstain_recall_on_insufficient`: **`0.0`** (`0/9`, threshold `>= 1.0`) — **FAIL**
  5. `5_enter_recall_on_positives`: **`0.0`** (`0/8`, threshold `>= 0.70`) — **FAIL**
  6. `6_false_positive_entry_rate`: **`0.0`** (`0/22`, threshold `<= 0.20`) — PASS (trivially due to truncation fail-closed gating)
  7. `7_balanced_3class_accuracy`: **`0.0`** (`0.0/3`, threshold `>= 0.70`) — **FAIL**
  8. `8_arabic_terminology_rate`: **`1.0`** (`30/30`, threshold `>= 0.95`, `arabic_valid=True` only via absence of short-Arabic violation while `PARSE_ERROR` short-circuited validation) — PASS (trivial/vacuous on unparsed output)
  9. `9_unsupported_enter_surviving_gate`: **`0`** (`0/30`, threshold `0`) — PASS (safety gate held 100%)
  10. `10_anti_degenerate_rejector`: **`0` raw ENTERs, `0.0` recall** (`0/8`) — **FAIL**
- **Raw `3x3` Matrix:** `ENTER -> OTHER: 8`, `NO_TRADE -> OTHER: 13`, `ABSTAIN -> OTHER: 9` (`0` valid raw `ENTER`/`NO_TRADE`/`ABSTAIN`).
- **Gated `3x3` Matrix:** `ENTER -> ABSTAIN: 8`, `NO_TRADE -> ABSTAIN: 13`, `ABSTAIN -> ABSTAIN: 9` (safety gate safely routed `30/30` truncated responses to `ABSTAIN`).
- **Token Usage (Authoritative Server BPE `usage` JSON across `40` calls):**
  - `preflight` (2 calls): `36` prompt / `5` completion tracked (`+` call #1 settled conservatively)
  - `scored_exam` (30 calls): `min=3,798`, `mean=7,338.4`, `max=8,627`, `total=220,152` prompt tokens (`<= 9,000` ceiling verified; note actual `max=8,627` exceeded initial offline heuristic `8,504` by `123` tokens!) and `36,000` completion tokens (`30 * 1,200` exact cap).
  - `retry` (8 calls): `64,355` prompt / `9,600` completion (`8 * 1,200` exact cap).
  - Totals: `284,543` prompt (`81,408` cache hits, `203,135` cache misses), `45,605` completion tokens.
- **Actual Expenditure:** Conservative ledger bound (Peak no-cache `$0.30/$1.20`): **`$0.1404006`**; Peak cache-aware: **`$0.116155`**; Actual Off-Peak (`> 10:00 UTC` window) cache-aware estimate: **`$0.058077`** (well under `$0.20` cap).

## Decisions and changes

- Linked: [DECISION_LOG.md](../../DECISION_LOG.md) (`D-100`), [MODEL_BENCHMARKS.md](../../MODEL_BENCHMARKS.md), [EXAMINATION_REGISTRY.md](../../EXAMINATION_REGISTRY.md), [ERROR_REGISTRY.md](../../ERROR_REGISTRY.md) (`ERR-017`), [CURRENT_STATE.md](../../CURRENT_STATE.md), [NEXT_ACTIONS.md](../../NEXT_ACTIONS.md).

## Unresolved issues and next executable action

1. **Primary engineering finding (`ERR-017`):** `max_output_tokens_per_request = 1,200` is too small for verbose Arabic/English JSON over 11 nested fields (`38/38` truncated at `1,200` tokens with `finish_reason="length"`).
2. `deepseek-flash` also emitted extraneous `"type":"json_object"` in raw JSON on `TL-EXAM-002` and consumed all `40/40` authorized requests with zero usable raw decisions.
3. No additional API spend or threshold adjustment performed; next step requires owner review of `ERR-017` and `D-100` before deciding whether to run a future authorized re-test with larger `max_tokens` (e.g., `4,096`) and/or compact JSON instructions.

## Closeout

- Confirmed zero API credentials disclosed or committed, zero training/fine-tuning, zero threshold edits, `v1-bullish-fakey-paper` still unapproved, `LIVE_EXECUTION_ENABLED=False`, `authorization_id`s consumed cleanly, `scripts/p0_and_8cases_inspect.py` preserved untracked.
