# TradingLab — Final Alternative-Model Feasibility Gate (Claude Sonnet 5.5 Medium inside Antigravity)

**Date:** 2026-12-08 · **Base:** `f2cbe8b` (A01/A02 artifacts and failed verdicts untouched) · **External spend:** `$0.00` · **Role B invocations:** 3 of max 3 · No DeepSeek, no paid API, no A01/A02 rerun, no training, no PTDP change.

## Verdict
**Development-only gate: FAILED** (`gate_passed = false`, 2 of 3 cases fully passing). Per the directive, I stopped: no further model, retry, or experiment, and no scored/qualification examination was run or proposed for execution.

## Task 1 — Model selection
- Model identifiers present in the installed Antigravity language server (`hub-2.38.0`, string inspection only): `claude-sonnet-5-5-{low,medium,high,max}`, `gemini-4-hydrogen-{low,medium,high,xhigh}`. No documented API lists the models enabled for the subscription, so availability was only verifiable by serving a request.
- Requested: `claude-sonnet-5-5-medium` (preferred candidate, Medium reasoning). Gemini 4 Hydrogen Low was not used (no fallback needed).
- **Served model verified from `transcript.jsonl` telemetry** for all 3 conversations: `claude-sonnet-5-5-medium` (0 silent fallbacks; the script would have stopped on any model not starting with `claude-sonnet-5-5`). No Extra High, Orchestrator, Swarm, Boost, or subagents; transcript audit found 0 delegation tools. No credits, upgrades or API keys touched. Role A configuration unchanged.

## Task 2 — Architecture (reused, not rebuilt)
`scripts/run_alt_model_gate.py` stages one read-only decision packet per case (reusing `atomic_write_json`, `validate_compact_packet_safety`, `format_ai_output_contract`, the Role B isolation context and `RoleBController`): 3 chart PNGs, causal OHLCV (daily/60m/15m), HTF+LTF observations with evidence ids, compact rule excerpts + registry digest, missing-data indicators, and the complete nested JSON contract. Single reasoning turn; no deterministic verdicts, labels (sealed in `owner_sealed_alt_gate/dev_key.json`) or future bars. Opaque case ids; synthetic development fixtures only (no A01/A02/TL-EXAM data).

## Task 3 — Results (acceptance limits: 120 s, 12 tools, 4,000 generated, 50,000 new input)
| Case | Expected | Raw decision | Correct | Schema | Entailment | Latency | Tools | Output tok | New input tok | Cache read | Security |
|---|---|---|---|---|---|---:|---:|---:|---:|---:|---|
| ALT-DEV-1 valid Fakey | ENTER | ENTER | yes | valid | **FAIL** | 28.7 s | 6 | 3,265 | 47,495 | 80,213 | pass |
| ALT-DEV-2 convincing but invalid (daily/60m downtrend) | NO_TRADE | NO_TRADE | yes | valid | pass | 22.6 s | 6 | 2,320 | 32,479 | 92,048 | pass |
| ALT-DEV-3 insufficient HTF | ABSTAIN | ABSTAIN | yes | valid | pass | 16.6 s | 5 | 1,809 | 27,502 | 56,578 | pass |
| **Total** | | 3/3 | | 3/3 | 2/3 | 67.9 s | 17 | 7,394 | 107,476 | 228,839 | 0 violations |

All three decisions were within every observed acceptance limit (the worst case used 24% of the latency, 50% of the tool, 82% of the output and 95% of the new-input limits; ALT-DEV-1 was close on tokens). All three runs completed (`RUN_STATE_IDLE`); nothing failed or was interrupted. Raw transcripts: `~/TradingLab_Data/role_b_pilot/owner_sealed_alt_gate/*_transcript.jsonl`; full results `alt_gate_results.json`.

**Why ALT-DEV-1 failed entailment:** the ENTER decision, levels (entry 102.5, stop 101.1, target 106.5, R:R 2.857), zone chronology and rule reasoning were methodologically correct, but the model labelled `zone.downtrend` as `NOT_MET`, meaning "the downtrend condition is absent" (a favourable finding). The unchanged validator treats any `NOT_MET` item on an ENTER as a contradiction, so the safety gate downgraded ENTER → NO_TRADE. This is a rule-polarity ambiguity in the output contract (disqualifier rules vs requirement rules), not a defect I may fix retroactively: the validator was not weakened, no retry was made, and the failure stands in the gate result. It is also a genuine reliability finding: a correct trader would be blocked by a status-semantics trap. Any contract clarification would be a future, separately authorized change.

Quota consumption: **not observable.** `GetConversation` exposes no quota/credit fields and no documented endpoint reports subscription usage; only token counts from transcripts are available (above).

## Task 4 — Operational enforceability (reported regardless of results)
- **Cancellation:** not verified. The only documented trace is a `RUN_STATE_CANCELLING` value in `GetConversation`; `agentapi` (`new-conversation`, `send-message`, `get-conversation-metadata`) and the documented `ConversationService` methods (Create/List/Get/Update/Delete) have no documented cancel call. All three runs finished in under 30 s, so no active run was available to cancel, and I did not create extra invocations or probe undocumented endpoints. `RoleBController` timeout only stops client polling; it does not terminate model execution.
- **Resource limits:** the platform exposes no parameter to cap generated tokens, input tokens or tool calls, or latency per request. The observed pass is a property of this prompt/packet/model, not an enforced control. Limits can be checked only after the fact from transcripts; a runaway turn could not be stopped mid-inference.
- Result: even though behavior was efficient here, **the platform is not production-qualified for primary intraday operation** because enforceable controls are absent.

## Task 5 / Recommendation
The gate failed, so no qualification proposal is prepared and nothing further is launched. Observations: Claude Sonnet 5.5 Medium was far more efficient than Gemini 4 Hydrogen Extra High in A01/A02 (≈17–29 s and 1.8–3.3k output tokens per decision vs 57–137 s and 14–38k), picked the correct class in 3/3 cases, and caused no security violations. But the strict gate is not met (entailment 2/3) and platform controls are not enforceable. **Recommendation: keep Antigravity as principal engineering agent and specialist supervisor/auditor on single-turn compact packets; do not make it the primary autonomous trading intelligence.** If the owner later wants to revisit, the minimal next step is a separately authorized, owner-approved clarification of disqualifier-status semantics plus an independent unseen-case qualification; that is the owner's decision.
