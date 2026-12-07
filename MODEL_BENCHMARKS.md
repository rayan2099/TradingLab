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
- **Acceptance criteria:** 10 frozen scorecards (`3_entailment_pass_rate = 1.0` exact) + full `3x3` confusion matrix (`ENTER / NO_TRADE / ABSTAIN`) + primary failure preservation in `run_scored_examination()`. **Status:** STAGED OFFLINE (no paid calls executed).
