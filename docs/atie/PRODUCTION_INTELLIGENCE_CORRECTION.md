---
type: implementation report
status: IMPLEMENTED and TESTED offline. NOT validated with a real model. Not evidence of profitability or improved intelligence.
date: 2026-12-12
base commit: d4ea016 (branch atie-002/integrated, local, never pushed)
---

> **Superseded in part (2026-12-13, TL-MAC-001).** The mandatory `zone.broken_high` and `pattern.fakey`, and the 15m-only trigger, no longer apply to ATIE. See `docs/atie/METHODOLOGY_AUTHORITY_CORRECTION.md`. The text below is the historical design.

# Production intelligence correction (owner assignment 2026-12-12)

Scope followed: start from the production path (`atie/loop.py`), not the examination adapter; reuse existing capabilities; change only where a production gap is demonstrated; no new examination system; no deterministic signal bot; no change to risk controls, the owner economic policy, PTDP or methodological authority. No paid inference, no real trading, no protected data, no budget reset, no push. The closed TL-INT-48 sitting and its evidence were not touched.

## 1. The production path as traced (observe to risk execution)
| stage | production code | what it already does |
|---|---|---|
| observe | `Examination.brief` (`atie/loop.py`), `universe_overview` (`atie/tools.py`), `structure_context` (`atie/context.py`) | neutral per-symbol rows; host-measured D-116 structure (60m, daily) for every symbol; stale claims restated against the current measurement |
| event investigation | `Monitor` (`atie/monitor.py`), `events` tool | priority delivery, lifecycle states, invalidation alerts, wake budget |
| perception | `core/market_tools.py` ops via `ToolHost._one` | candles, structure, pivots, areas, gaps, volume, breaks, shapes, multi-width swings, SMA/RSI, fib, patterns, weekly (about 20 ops; verified rows and candle ids) |
| knowledge | `KnowledgeTools`, `rules` tool, `his_words_candidates` | Abu Abdullah's verbatim words first; bilingual terms by rule id; citation by unit_id with host-rendered passage |
| decide | `C.parse_reply_ex` (`atie/contract.py`) | strict schema, exact error text in the one repair message |
| verify | `CTX.check_observations`, `Examination.try_entry` | claim checks, evidence-id and cross-symbol checks, mandatory rules, risk guard, 2.0R owner policy, target-evidence verification, trigger verification, PTDP permit |
| execute | `RealisticAccount.open_long` (permit required), `process_bar` | next-bar-open fills, gap handling, drawdown latch, R re-check at the actual open |

None of the above was rebuilt. Items below are additions around it.

## 2. What is demonstrated in production and what is not
Measured from the recorded ATIE-002A-LIVE-001 journal (38 decisions, 27 ticks, 12 wakes, 5 malformed replies):
- 14 of 38 decisions declared MISSING_EVIDENCE; only that state received an investigation nudge. 19 declared CONFIRMED_NEGATIVE and 3 NONE with no check of what they rested on.
- 2 decisions named a focus symbol with zero market evidence shown that tick; 4 named a focus symbol on a tick with zero tool rounds (decision records `focus`, `evidence_seen`, tick `tool_rounds`).
- Knowledge was used in production when the agent chose to (units shown in 6 of 38 decisions); entries carry `knowledge_refs` as optional.
- The 5 malformed replies were journaled with 200 characters of raw text only, so the replies cannot be reconstructed.
- Tool requests were never journaled, so investigation and tool utilization could not be measured after the fact.
Not demonstrated, not changed: knowledge ranking or corpus coverage (zero requests in the diagnostic does not prove a retrieval defect; the TL-INT-48 instrument has its own wire and library view, separate from production); perception exposure (already present, see above); the D-116 structural interpretation and corrective-versus-reversal test (existing states include CORRECTIVE_IN_UPTREND and tests exist); the examination's comparison `entry` schema failures belong to the exam wire instrument, whereas the production contract already rejects a non-number with an exact message (`entry.entry must be a number`).

## 3. Corrections (file and function, prior mechanism, before and after, regression, unknown)
Evidence: `artifacts/production_intelligence/BEFORE.json` (current code before the change) and `AFTER.json`, produced by `scripts/production_intelligence_repro.py` (scripted stand-ins, synthetic fixtures, no model).

| # | change | production location | prior failure mechanism | before to after (offline) | regression tests | remaining unknown |
|---|---|---|---|---|---|---|
| 1 | Coverage follow-up: when a terminal decision names a symbol (focus or entry) for which the agent requested no market evidence this tick and tool rounds remain, ONE neutral message states the facts (frames retrieved, rounds left) and says nothing is required and no conclusion is suggested | `atie/investigation.py` (`coverage`, `follow_up_text`); `Examination.run_tick` | only MISSING_EVIDENCE was ever questioned; a CONFIRMED_NEGATIVE or NONE decision on an unexamined symbol was accepted silently | S1: calls per tick 1 to 2, `coverage_nudges` 0 to 3, still no tool forced and the decision accepted; S2: after the offer the agent's candle request is answered and `evidence_seen` 0 to 4 | `test_available_but_unrequested_...`, `test_the_follow_up_is_answered_...`, `test_valid_examined_symbol_...`, `test_a_decision_that_names_nothing_...`, `test_switching_the_follow_up_off_...` | whether a real model uses the offer; added cost is at most one call per tick inside the existing per-tick call bound |
| 2 | Entry repair round: when an entry's COMPLETENESS or cited evidence is wrong (ids never shown, ids shown for another symbol, no ids, malformed or empty rule assessments, an omitted mandatory rule, target-evidence format, trigger verification, missing pretrade fields) the agent is told once, in the host's own words, and may correct from evidence it was shown, ask for more, or drop the entry | `Examination.entry_repair_problems`, `run_tick` | refusal ended the tick; the agent never learned why within the tick (S4 before: refused, `entries_accepted` 0) | S4 after: 1 repair round, entry accepted, prices identical in both raw replies; resend of the same entry stays refused with the original reason | `EntryRepair` class (6 tests): bounded to one round, price and risk problems never repaired (R 1.2 stays refused, target not moved), a NOT_MET requirement is not repaired, helper words equal the legacy refusal words, off switch | a real model might use the round to add unsupported evidence; the host still verifies every id and gate |
| 3 | Raw replies preserved | `run_tick` malformed path, `journal_reply` | 200 characters kept (S5 before) | S5 after: whole reply up to 20,000 characters, sha256, true length | `test_a_malformed_reply_is_preserved_whole_with_its_hash`, `test_the_repair_feedback_...exact_parser_error` | none |
| 4 | Tool requests journaled (counts only, no content) | `ToolHost.request_log`; tick and wake records | utilization unmeasurable (S6 before) | S6 after: tool, op, symbol, frame, ok, refused, tokens per request | S2 and S6 assertions | none |
| 5 | Decision basis labels (measurement, never a gate) | `atie/investigation.py` `decision_basis`; `decision` journal record; `atie/metrics.py` | no way to separate justified abstention from abstention on nothing examined | counts in `investigation_basis` of the report: ENTRY_PROPOSED, INVESTIGATION_PENDING, NO_TRADE_EVIDENCED, NO_TRADE_FOCUS_NOT_EXAMINED, NO_TRADE_ON_BRIEF_ONLY, plus delivered event symbols neither named nor examined | `test_basis_counts_reach_the_performance_report`, event-symbol unit test | the labels describe process, not decision quality |
| 6 | Config switches | `ContextConfig.coverage_follow_up` and `entry_repair_rounds` (production default ON) | n/a | off restores the previous call counts exactly | switch tests | none |

Unchanged on purpose: every risk limit, the 2.0R rule and its re-check at the open, target evidence, PTDP, the knowledge corpus and ranking, the D-116 definitions, the monitor and wake budgets.

## 4. Verification summary
- `atie` suite: 276 tests pass (258 existing, 18 new). The existing helper `run()` in `atie/tests/test_atie.py` now defaults the two new switches OFF, with a comment, because those older tests pin the previous single-decision path; the new module and the reproducer use the production defaults.
- Message-level checks (`test_no_future_information_...`, `test_the_follow_up_is_answered_...`): every candle id inside every constructed model message, including the new follow-ups and results, is at or before the tick, and the evidence delivered after a follow-up appears in the very conversation the offer is in.
- Fixtures cover: valid (examined), invalid (unshown ids, omitted mandatory rule, low R), truly incomplete (MISSING_EVIDENCE with no rounds left), genuinely unavailable (unknown symbol, a failed answer is not counted as evidence), and available-but-unrequested.
- Offline dress rehearsal and `--mode readiness --data synthetic` still pass with the corrections on. Frozen rehearsal artifacts were restored after running them.
- Skipped or not run: core, runtime and practice suites (no file in those trees changed); no run against a real model; no replay.

## 5. Scripted versus actual behaviour
Everything above measures how the production loop handles scripted replies. It says nothing about how DeepSeek Flash (or any model) behaves. Whether the follow-up changes investigation, whether the repair round improves entries, and whether either helps or hurts after-cost results are unmeasured. Calling the offline results intelligence or profitability evidence would be wrong.

## 6. Readiness for a separately authorized unseen-market replay
Verdict: the production path is ready offline; an unseen replay is BLOCKED on inputs only the owner can supply.
1. No unseen market data exists on disk. The exposure registry lists every window to 2026-12-03 as EXPOSED and 2022 and 2023 as PROTECTED. A window from 2026-12-04 onward needs a data fetch that needs the owner's authorization (external request and provider key). I did not fetch anything.
2. `live` needs a new owner-issued id and an `AUTH_LIMITS` entry for it; none exists for a second run. The runner also requires a clean committed tree, the registered PTDP protocol (present) and `--owner-authorization-ref`.
3. Measurements the replay report will carry, all existing or added here: opportunity detection (monitor events delivered, examined and missed), false approvals (entries accepted that lose or that review marks wrong, from `citations.json`, the decision audit and outcomes), justified abstention (basis labels and event symbols ignored), risk (drawdown, limits), after-cost P&L with random-matched and buy-and-hold baselines. Fewer than 30 trades means risk-adjusted metrics are not reported and no profitability claim is possible.

## 7. Exact proposed replay command (for owner approval; not run)
Preconditions: owner issues the id and authorizes the data window; I add the `AUTH_LIMITS` entry and commit; working tree clean.
```
python -m atie.run_examination --mode live --auth-id ATIE-002A-LIVE-002 \
  --owner-authorization-ref <owner message id> --model-config atie/model_config_deepseek_flash.json \
  --cap-usd 3.00 --max-calls 300 --sessions 6 --monitor \
  --symbols AAPL,MSFT,NVDA,AMZN,META,GOOGL --start 2026-12-04 --end 2026-12-11 \
  --out artifacts/atie_002a_live_002
```
Cost bounds: 6 sessions at 6 ticks a day is 36 ticks; the loop allows at most 6 calls per tick (unchanged, the new follow-up and repair rounds sit inside that bound) so at most 216 scheduled calls plus at most 40 wake calls: 256, below the proposed 300. Hard stops: USD 3.00 ledger cap (worst case per call USD 0.0142), 300 calls, wake spend USD 0.30. Expected spend from ATIE-002A-LIVE-001 (about USD 0.0036 per call) is about USD 1.0 for 300 calls. The run is `DEVELOPMENT_SMOKE_TEST` unless the window is confirmed unseen and the owner so classifies it.
