---
type: implementation report
status: IMPLEMENTED and TESTED offline. NOT validated with a real model. No new replay.
date: 2026-12-13
authorization: owner message cmsg_01HQSEBXCPjGGo16mFvVNwDu94EKDg9jzUcZAHWfQxQRJ2
base: 857800f (run frozen at 60055a7; agent code at 6ae2da5)
---
# ATIE-002A-LIVE-002 targeted production correction

No paid inference, data fetch, replay, protected data or real trading. No change to methodology, risk limits, the 2.0R policy or PTDP. The original run directory, ledger and evidence ZIP (SHA-256 `ac3ee59fa77453af…`) are preserved and unchanged.

## 1. Context-bound handling
Code: `Examination.extend_if_fits`, `input_limit`, `run_tick` and its `finish` (`atie/loop.py`).

| | before | after |
|---|---|---|
| appended messages | only tool results were checked against the input limit | every path checks the COMPLETE next request: brief, format repair, forced-decision notice, "no more requests", CONTEXT_FULL, investigate-now, coverage follow-up, entry repair |
| over the limit | `BudgetedModel` refused, the loop treated it as a budget halt for the whole run | nothing is appended; a `context_bound` record is journaled; only that review ends or the current decision is accepted; an input-size refusal from the model wrapper is also local |
| the decision in hand | discarded | kept. If a follow-up was sent and the review cannot finish, the followed-up decision is applied with `investigation.complete=false`. Its entry is NOT executed if the agent had asked for more evidence after it, or if the run is halting |
| run-level halts | ledger refusal, reservation or billed-input breach, output breach, two transport failures, drawdown | unchanged |

**Reproduction of the 29,680 halt** (`scripts/live002_review_reproduction.py`; one review rebuilt from the preserved records, not a replay, no model):
- Unchanged code (857800f): the three requests are byte-identical to those recorded, then `INPUT_BOUND_EXCEEDED_NO_CALL_MADE est=29680 > 28181`, run halted, no decision journaled (`artifacts/live002_correction/BEFORE_halt_review.json`).
- Corrected code: same three identical requests, follow-up not sent, decision journaled with the investigation marked incomplete, no run halt (`AFTER_halt_review.json`).

## 2. Observation verification
Code: `as_number`, `parse_structure_label`, `check_observations`, `restate_claims` (`atie/context.py`).
- A string that is exactly one number is compared as a number. Anything else (two numbers, prose, thousands separators, booleans) is `malformed`.
- A structure value is read by its label only when nothing but swing names, numbers and punctuation follows it. A label followed by other words is `unverifiable`; no label is `malformed`; only a readable value that differs from the host measurement is `contradicted`.
- The journal keeps the original value; `parsed_value` is added. Counters now separate contradicted or rejected, malformed and unverifiable.
- The 10 recorded "contradictions", re-checked at their own cutoffs (`RECHECK.json`): 9 verified, 1 malformed (prose), 0 genuine contradictions. Tests keep genuine contradictions contradicted.

## 3. Investigation depth
Code: `level_claims`, `follow_up_text`, `decision_basis` (`atie/investigation.py`).
- When the decision's text states a missing or limiting level or target (or leans on a daily or weekly level) for a symbol whose daily levels this review never requested, the one follow-up states which frames were searched and which were not. It carries no price, says nothing about what the other frames contain, and suggests no conclusion. A MISSING_EVIDENCE follow-up carries the same facts in the same single message.
- META, 2026-12-08 10:30: the recorded decision is flagged (level searches on 15m only, none on 60m or daily). The follow-up text names no price above the market. A daily pivot request at that cutoff returns candles no later than 2026-12-07.
- Over the 20 journaled decisions of the run, the check flags 9. That is a lot of follow-ups: at most one extra call per review, inside the existing per-review bound, plus context. In the recorded META case the follow-up would not have fitted, so it would not have been sent.

## 4. Tests
`atie/tests/test_live002_corrections.py` (21 tests): each appending path at its limit, later reviews continue after a local limit, wrapper refusal local versus spending halts global, held decision and held entry, numeric strings, recorded label formats, genuine versus ambiguous claims, level-claim detection and its neutrality. Full `atie` suite: 297 tests pass (276 existing unchanged, 21 new). Offline dress rehearsal passes; its frozen artifacts were restored. The earlier production-intelligence reproduction gives identical output. Core, runtime and practice suites were not rerun (those trees are unchanged).

## 5. Window classification and data notes
- The LIVE-002 freeze says `run_class: UNSEEN_WINDOW_REPLAY` and `novelty_audit: NO_UNSEEN_DATA_AVAILABLE`. They measure different things. The class was declared by the authorization entry. The audit looked only at the datasets `alpaca_sip` and `alpaca_sip_r3`, so it never examined the new dataset at all. "Unseen" therefore rested on my search of local files and journals for 12-04 to 12-11 bars before the fetch, not on the audit. It shows the bars were not on this machine; it cannot show the model never saw those dates in training.
- The original freeze is not edited. Going forward the audit examines every `alpaca_sip*` dataset and the freeze statement says the class is declared, not established by the audit.
- **December 2 to 3 fetch.** Besides the authorized 12-04 to 12-11, I fetched 12-02 (to check consistency against the existing data: open, high, low and close equal on every overlapping bar, some volumes differ, existing values kept) and 12-03 (warm-up context, so history had no hole). Hashes: `artifacts/atie_002a_live_002_prep/data_sha256.txt`.
- 12-04 to 12-11 is now EXPOSED. 12-08 10:30 onward was never shown to the model but is treated as exposed.

## 6. Unresolved
- No evidence about real-model behaviour for any of these changes.
- Context pressure itself remains: the brief is about 15,000 estimated tokens late in a run, so deep reviews often have no room for a follow-up. Reducing the brief or raising the input bound was not authorized and was not done.
- Level-claim detection is a text heuristic (English, a few Arabic phrases): it can miss phrasings and can flag a claim that did not depend on a daily search.
- The malformed rate of the model's observation format is unchanged; the brief does not restate the accepted format beyond the system prompt.
