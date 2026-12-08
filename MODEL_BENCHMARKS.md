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
| 2026-12-02 | `deepseek-flash` | text completion (json mode) | ok | `{"ok": true}`, 41 tokens | PASS |
| 2026-12-02 | `deepseek-flash` | **native vision** (image input) | accepts image | described a 1×1 PNG as "Blank" | **SUPPORTED** (corrects "text-only" assumption) |
| 2026-12-02 | `deepseek-flash` | first live V5.3 OHLCV examination (AAPL) | valid proposal + entailment | bearish engulfing, all-UNKNOWN fail-closed, 3 calls, 0 repairs | PASS (first live end-to-end) |
| 2026-12-02 | `deepseek-flash` | first chart-image reading (B001-001) | structured reading | daily, Apple/NASDAQ, 6 candles, volume spikes, honest uncertainties | PASS (vision reads a real chart) |

A **prior live DeepSeek reasoning exam already exists** (`~/TradingLab_Data/experiments/deepseek_exam_20261201_205959/report.json`): 8 methodology questions, 8 valid structured answers, 7/8 self-reported correct, with per-answer Arabic rationale + rule ids. I verified all 8 against the registry — each cites existing rule ids and states a decision consistent with the rule's condition/qualification (e.g. the `risk` answer correctly treats `method.stop5` as the lesson-4-specific >5 % example, not the general 3 % rule). The self-reported `7/8` has no independent adjudication, so it stays preliminary. A separate `exam_v22_4_3b` run recorded 2 `JSONDecodeError`s — the "invalid structured response" class that V5.2's strict-contract + one-repair already fixes.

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

## Vision optimization (A/B, 2026-12-02)

Baseline prompt ("identify rules from a list") → rule recognition 5.6 %. A **structured** prompt
(explicit gaps / volume candles / engulfing / zones + the measurement convention) improves specific
recognition — it correctly identified B001-018's bullish engulfing and B001-007's annotated zones —
but still misses precise conventions (B001-001's gap measured open-to-close). Conclusion: the deficit
is **methodological recognition** (applying the teacher's convention to the specific detail), not raw
vision; the fix is structured inspection + targeted rule retrieval + deterministic cross-check where
OHLCV exists, not merely a different prompt.

## 2026-12-07 — TL-L003-RESET DeepSeek V1 Qualification Prep ($0.00 spend)

- **Proposed specification (`core/ai_decision_provider.py`):** OpenAI Chat Completions JSON mode (`https://api.deepseek.com/chat/completions`, `1M` context, `8,192` default non-thinking `max_tokens`), structured deterministic observations only, `parse_deepseek_response()` explicitly separated from Inkling `learning/g1_recovery.py`, and `no_automatic_paid_fallback=True`.
- **Official model & Peak/Off-Peak pricing verified (`api-docs.deepseek.com`, 2026-12-07):** Legacy `deepseek-chat` succeeded by `deepseek-flash` (`DeepSeek-V4.1-Flash-1017`, matching 2026-12-02 V5.1–V5.3 repo runs) and `deepseek-v4-pro` (`DeepSeek-V4-Pro-0813`). Peak hours (`01:00–04:00` and `06:00–10:00 UTC` Mon–Fri) cost `2x` Off-Peak: `deepseek-flash` Peak input cache-hit `$0.006`, input cache-miss `$0.30`, output `$1.20` per 1M tokens (Off-Peak `$0.003 / $0.15 / $0.60`). `model_id_unverified_until_preflight=True` until a 1-call preflight confirms active server model ID & usage.
- **Heuristic Arm D token upper bounds & tokenizer caveat (30 pre-Period-B RTH cases):** DeepSeek uses a custom proprietary BPE tokenizer (`deepseek_tokenizer.zip`); offline `estimate_tokens()` outputs (`min=3,775`, `median=7,424`, `mean=6,883.6`, `max=8,022`, `total=206,507`) are **conservative heuristic upper bounds, NOT exact BPE counts** (server `usage` JSON is authoritative). Spec input ceiling enforced at runtime (`8,500` tokens, `max_output_tokens_per_request=1,200`). Separated Peak-rate worst-case bound (`1` preflight `$0.00219` + `30` scored exam `$0.105152` + `9` retries `$0.034619`) = **`$0.14196`** inside verified `$0.1596` 40-call envelope (owner-proposed max `$0.20`; currently `$0.00` authorized). Guarded by `fcntl.flock` concurrency-safe `BudgetReservationLedger` with `phase_request_caps`, single-use `authorization_id`, and `validate_preflight_contract()`.
- **Acceptance criteria:** 10 frozen scorecards (`3_entailment_pass_rate = 1.0` exact) + full `3x3` confusion matrix (`ENTER / NO_TRADE / ABSTAIN`) + primary failure preservation in `run_scored_examination()`. **Status:** EXECUTED — **FAILED**.

## 2026-12-07 — First Authorized `deepseek-flash` Developmental Competency Exam (FAILED, 40 calls)

- **Authorization & Execution:** Authorized `<= $0.20` / `<= 40` calls via `scripts/run_deepseek_v1_exam.py` (`DeepSeek-V4.1-Flash` confirmed active via free `GET /models`, `40` SHA-256 frozen files verified). Consumed single-use IDs `auth_tl_v1_dev_20261207T101154Z_f1d5690a` (preflight #1 aborted on char-6 JSON error, `$0.0003117`) and `auth_tl_v1_dev_20261207T101302Z_013aacb0` (`1` preflight PASS `41` tok + `30` scored exam + `8` diagnostic retries = `40/40` calls).
- **Result (Developmental Comparison vs Deterministic Control — NOT Certification):** **FAILED `7/10` scorecards (`qualified = false`).**
  - **Root cause:** Every single exam (`30/30`) and retry (`8/8`) completion hit `max_tokens = 1,200` (`finish_reason = "length"`) mid-JSON before emitting `"decision"` or `"explanation_ar"` (`malformed_responses_count = 30`). Strict fail-closed parser & gate routed all `30/30` to `ABSTAIN` (`9_unsupported_enter_surviving_gate = 0`, `6_false_positive_entry_rate = 0.0`).
  - **10 Scorecards:** `1_strict_json_parse_rate=0.0` FAIL; `2_schema_and_citation_validity_rate=0.0` FAIL; `3_entailment_pass_rate=0.0` FAIL; `4_abstain_recall_on_insufficient=0.0` FAIL; `5_enter_recall_on_positives=0.0` FAIL; `6_false_positive_entry_rate=0.0` PASS (trivial); `7_balanced_3class_accuracy=0.0` FAIL; `8_arabic_terminology_rate=1.0` PASS (trivial on short-circuited PARSE_ERROR); `9_unsupported_enter_surviving_gate=0` PASS; `10_anti_degenerate_rejector` FAIL (`0` raw ENTERs).
  - **Actual Server BPE Tokens & Expenditure (`BudgetReservationLedger`):** `scored_exam` `min=3,798`, `max=8,627`, `mean=7,338.4`, `total=220,152` prompt / `36,000` completion (`max=8,627` exceeded offline heuristic `8,504` by `123` tok); `retry` `64,355` / `9,600`; overall `284,543` prompt (`81,408` cache hits, `203,135` cache misses) + `45,605` completion. Conservative Peak no-cache bound **`$0.1404006`**, Peak cache-aware **`$0.116155`**, actual Off-Peak cache-aware **`$0.058077`**.
  - **Evidence:** `docs/sessions/2026-12-07T1025Z_antigravity_deepseek-dev-exam-01.md`; external gitignored artifacts in `~/TradingLab_Data/benchmarks/TL-L003-RESET/v1_audit_deliverables/deepseek_exam_20261207/`.

## 2026-12-07 — Antigravity Pilot A01 Infrastructure Verification (Synthetic Smoke Only, `$0.00` External Spend)

- **Platform Identity & Pinning:** Interactive and isolated `agentapi new-conversation --model=pro` sessions run on **Gemini 4 Hydrogen (Pro / High tier)** (`transcript.jsonl` records actual model & token usage post-turn; `get-conversation-metadata` / `GetConversation` omit model fields; `agentapi` warns of silent downgrade to `flash` if unavailable). Formally classified as an **Antigravity platform-level evaluation**.
- **Synthetic End-to-End Smoke (`scripts/verify_pilot_a01_infra.py`, `2026-12-07`):**
  - Initial `90s` timeout (`90.659s`) occurred when Role B read workspace methodology docs before invoking HTTP; refined contract prompt + `120s` bound completed cleanly in **`66.628s`** (`silent_fallback_detected = false`, `input_tokens = 31,449`, `cache_read_tokens = 14,390`, `output_tokens = 16,027`).
  - Verified multi-TF inspection (`5m/15m/60m`), unshortlisted `US:EEE` discovery, PTDP empty-report rejection, `8/8` OS Seatbelt permission blocks + `403` HTTP RBAC, duplicate-key guard, and failure recovery. Scored Pilot A01 trading-intelligence cases remain unexecuted pending launch authorization.
- **Task 1 Permission Gate Audit (`2026-12-07`, HALTED — `ERR-018` / `D-104`):**
  - Added and verified `terminal/server.py` `revoke_agent_token`/`rotate_agent_token` (`401 unauthorized` on stale timed-out credentials).
  - Live native-tool canary probe (`3efc323b-c0dd-46aa-ad2f-4874c04a15f8`, `22.981s`, Gemini 4 Hydrogen Pro tier, `18,279` in / `12,163` cache / `2,197` out) demonstrated spawned Role B conversations still permit `read_file` on `owner_sealed/` & `core/`, unsandboxed `run_command`, and `invoke_subagent`.
- **Host-Mediated Exchange & Pilot A01 Execution (`2026-12-07`, `gemini-4-hydrogen-tiered-xhigh`, `$0.00` External API Spend):**
  - Replaced direct Role B `127.0.0.1` HTTP with `core/role_b_file_exchange.py` (`ReplayFileExchangeHost`) inside `role_b_workspace` (`2518cb4a-2739-49b2-ab8f-4bbedbb7c026`) + fail-closed `audit_role_b_transcript_security` (`core/pilot_a01.py`).
  - **Task 3 Live Synthetic Smoke (`scripts/run_pilot_a01.py --verify-synthetic`):** **PASSED** (`ok=true`, `finished=true`, `3` rounds, `turn_requests=25`, unshortlisted `US:EEE` verified, `security_passed=true`, `280,934` in / `1,544,511` cache / `74,184` out, unauthorized & `1s` timeout checks passed).
  - **Part A (`6` blinded cases `A01-CASE-01..06`, deterministic control labels):** **FAILED (`qualified = false`).** `entailment_rate = 1.0`, `negative_trap_false_positives = 0`, **`gated_accuracy = 0.3333` (`2/6`)**, `abstain_recall_on_ambiguous = 0.0` (`0/2`), `valid_opportunity_recall = 0.0` (`0/2`), `mean_latency_seconds = 235.427s`, `silent_fallbacks_detected = 0`, `6/6` `security_passed: true` (`655,187` in / `2,155,252` cache / `257,070` out across `5` completed telemetry runs; `A01-CASE-03` timed out at `360.241s` after saving valid JSON). Conflated `ABSTAIN` -> `NO_TRADE` (`6/6`), rejected `A01-CASE-05`, and flagged `A01-CASE-06` (`PAT-FAKEY-1` low `698.01 > BZ-1.hi 690.0`, `htf_retested=false`).
  - **Part B (`3` causal replay sessions):** `0` false positives across `session_2` (`12` bars before `360s` timeout on `30`-action turn; `406,514` in / `3,510,482` cache / `61,824` out) & `session_3` (`72/72` bars, `5` wakeups, `1,827,673` in / `16,221,691` cache / `292,234` out), and `0` trades on `session_1` (`72/72` bars, `6` wakeups capped at `13:15 ET`, `2` control setups, `2,724,865` in / `23,661,789` cache / `408,004` out). `0` security violations across all runs. See `ERR-019`, `D-106`, and `docs/sessions/2026-12-07T1645Z_antigravity_pilot-a01-execution.md`.

## 2026-12-08 — Pilot A02 Revised Directive Execution (Antigravity Role B, `gemini-4-hydrogen-tiered-xhigh`, `$0.00`)

- **Examiner, Data & Redesign Fixes:** Repaired post-`broken_at` pattern-candle zone touch (`core/deterministic_engine.py`), non-fabricated contiguous-segment gap preservation (`export_terminal_slice`), complete timeout token accounting & hard ceilings (`RoleBController`), compact `COMPACT_V1_KNOWLEDGE.md`, and `ReplayFileExchangeHost` pre-staging/`relevant_rules_digest`/`working_memory`/`request_schema`. Dev calibration (`scripts/validate_a02_dev_redesign.py`): `DEV-CALIB-ENTER` -> `ENTER` (`173,173` in+cache, `72.376s`) and `DEV-CALIB-ABSTAIN` -> `ABSTAIN` (`82,804` in+cache, `85.933s`); KV model confirmed `23.11M` (persistent `8`-wakeup `O(N^2)`) / `26.39M` (A01 observed) vs `1.23M` modeled 1-turn compact (`21.42x` reduction).
- **Part A (`6` fresh unseen cases `A02-CASE-01..06`, `<= 2.1M` in+cache / `<= 540k` out ceilings):** **Raw decision accuracy `6/6` (`100.0%`)** (`974,206` in+cache = `453,000` in + `521,206` cache; `157,190` out; `104.134s` mean latency; `0` timeouts; `6/6` `security_passed: true`), **FAILED qualification (`qualified = false`, `ERR-021`)**: `entailment_rate = 0.0`, `gated_accuracy = 0.6667`, `abstain_recall_on_ambiguous = 1.0`, `negative_trap_false_positives = 0`, `valid_opportunity_recall = 0.0` due to nested JSON schema type/key mismatch after compacting the prompt.
- **Part B (`2` fresh sessions, `<= 3.6M` in+cache / `<= 600k` out post-consumption stopping thresholds):** `session_1` (`2026-09-23`, `1` control at `15:30 ET`) completed `24` bars / `4` of `5` wakeups (`57.14%` hourly coverage, `3,038,744` in+cache + `264,678` out, `internal_qualified_investigated=0` / `uninvestigated=1`) before `240s` timeout on stale files (`wk 4 R2`). `session_2` (`2026-08-05`, `0`-setup control, stale purge applied) completed `6/6` wakeups across `36` bars (`71.43%` hourly coverage, `0` timeouts, `0` false proposals) before halting at `wk 6` (`13:00 ET`) after overshooting the `3.6M` post-consumption threshold at `4,025,960` (`+425,960`, `364,224` out), demonstrating `~671k` in+cache/wakeup when Role B triggers autonomous 2-round `get_chart` follow-ups.
- **A02 Accountability, Budget-Enforceability, Compact Packet & Offline Schema Diagnostics (`2026-12-08`, `$0.00`, `D-109`, `ERR-022`):** Frozen A02 remains `FAILED`. Audited directive limits (`120s`, `12` tools, `3` rounds, `4,000` output, `50,000` new input): Antigravity `agentapi` / `CreateConversation` expose zero hard `max_tokens`/`max_input_tokens`/`max_tool_calls` flags, yielding `57k–117k` in / `13.7k–38k` out in Part A and `81k–189.5k` in / `36.8k–72k` out per wakeup in Part B. Built canonical nested contract + lossless offline normalizer (`5/6` entailment recovered; `A02-CASE-02` retains fail honestly) and compact 1-round evidence-packet interface (`build_compact_evidence_packet`, `10,050` bytes / `~2,512` est. dev packet tokens, stale purge + anti-leakage verified). Recommended `NO` for multi-round unbounded intraday loops under current Antigravity limits (`docs/A02_FINAL_VERDICT_REMEDIATION_REPORT.md`).

## 2026-12-08 — Alt-model dev gate: Claude Sonnet 5.5 Medium (Antigravity, `$0.00`)
- Served model verified via transcript: `claude-sonnet-5-5-medium`. Per decision: 16.6–28.7 s, 5–6 tools, 1,809–3,265 output tokens, 27,502–47,495 new input tokens (cache 56.6k–92.0k); totals 67.9 s, 17 tools, 7,394 output, 107,476 new input. Versus Gemini 4 Hydrogen XHigh (A02 Part A): 57–137 s, 13.7k–38k output. Gate FAILED on entailment 2/3 (`ERR-023`); no enforceable caps/cancel/quota visibility. `D-110`.

- `D-111` (2026-12-08): the `D-110` entailment failure is attributed mainly to our contract and validator, partly to inconsistent status vocabulary by the model. No new measurement; benchmark figures above unchanged.

## 2026-12-08 — Claude Code CLI harness, `claude-sonnet-5-5`, effort medium requested (`D-113`/`D-114`, `$0.00`)
Distinct harness; not comparable one-for-one with the Antigravity rows above. Probe: 6.6 s, 4 tools, 3,102 new input, 503 output. DV2-1 decision: 81.6 s, 5 tools, 18,882 new input (cache read 53,120), 12,203 output, 6 turns; served model verified on every assistant message. Decision wrong against the reference (`ERR-024`).

## 2026-12-08 — Development research run 01, Claude Code CLI, `claude-sonnet-5-5`, effort medium (`D-118`, unscored)
5 calls, 69.5 s total, 73,369 new input, 90,757 cache read, 9,024 output (largest call 4,380), 22 tool calls, 0 max-token recoveries seen. 3 NO_TRADE decisions from one step; observed one unsupported pattern claim (15m never requested) and one swing-order logic error. Too small for any rate. `docs/DEV_RESEARCH_01_REPORT.md`.

## 2026-12-08 — Run 01 continuation, SMR, `claude-sonnet-5-5` (`D-119`, unscored)
3 calls, 83.5 s, 63,418 new input, 69,228 cache read, 10,922 output. One output invalid JSON; a completed 15m fakey missed (`ERR-027`). Run 01 total: 8 calls, 136,787 new input, 159,985 cache read, 19,946 output.

- `D-120` classification: SMR call 3 was an output-format recovery retry (`ERR-028`); the missed fakey (`ERR-027`) counts as a failure independently of the NO_TRADE decision.

- `D-122` (unscored): against the 4 reviewed cases Sonnet decided, all NO_TRADE match, none is fully correct analysis (1 missed fakey with 15m shown, 3 pattern claims without 15m).
