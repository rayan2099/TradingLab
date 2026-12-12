---
type: readiness
status: TESTED offline with scripted fixtures. NOT a live run. UNVERIFIED: real-model behaviour, semantic relevance of delivered knowledge, financial performance.
date: 2026-12-12
---
# ATIE-002A readiness (offline)

> Updated 2026-12-12 by the final event-delivery correction: see `ATIE_002A_EVENT_DELIVERY_CORRECTION.md` (supersedes the event-delivery figures below; the readiness fixture now runs the whole 30-session window) and `ATIE_002A_EXECUTION_AUTHORIZATION_REQUEST.md`. The earlier statement that target evidence is not enforced is superseded by D-162.

Reproduce: `PYTHONDONTWRITEBYTECODE=1 .venv/bin/python scripts/atie_002a_readiness.py` (writes `artifacts/atie_002a_readiness/READINESS.json`: ids, counts, hashes, no knowledge text, no vendor data).

Integrated code commit: see the thread report and `READINESS.json` field `integrated_commit` (the commit the script ran on; evidence and docs commits follow it).

## Results (scripted agent, 6 synthetic symbols, 30 sessions, 20 scheduled ticks; numbers from `READINESS.json`)
- Monitoring coverage: every symbol-bar observed (`monitoring_coverage.share = 1.0`); 0 read errors.
- Events, wakes, latency, missed and dropped, dispositions: see `events`, `run.wakes`, `wake_table`, `investigation_latency_min`, `missed_or_dropped`, `dispositions` in `READINESS.json`. Every event ends in exactly one recorded disposition (tested). Latency is in in-session minutes. Wakes are triggered by the sparse wake kinds only; the wake table lists time of day and kinds per wake.
- 'Investigated' = the symbol was examined in the call that delivered the event (not use, not understanding, not unaided discovery). Symbols examined before delivery are recorded separately and nothing is credited or withdrawn.
- Daily-frame D-116 changes are deliverable at the next session's reviews (tested; 33 of 35 delivered in a 30-session run with a batch of 25).
- Model requests contained event batches, market candle answers, area-history answers and knowledge units: Abu Abdullah's verbatim Arabic (`AA_ORIGINAL`, text identical to the library) and project compilations labelled as such. Relevance is covered only by the lexical floor in the design doc section 5b. Item 8 is therefore met as REACH plus a lexical floor, not as semantic relevance.
- Mechanical entry and risk results: gross R below 2.0 refused, exactly 2.0 with unrounded prices accepted, 1.999999 refused, net below gross (`test_rr_policy`); position ceiling, aggregate open risk, no-leverage exposure, drawdown halt, stop distance, duplicate symbol, pending-order accounting (`test_portfolio_guard`); gap through stop, drawdown latch, PTDP permit chain (`test_atie`, `test_preflight`).
- Tests: 122 ATIE and knowledge tests, 393 core tests, runtime and practice suites: all OK.

## Maximum execution cost (calculation, not a run)
Worst case per call: 31,000 input tokens x USD 0.30/M + 4,096 output x USD 1.20/M = USD 0.014215. A 5-session window has about 30 scheduled ticks, at most 6 calls each (4 tool rounds, decision, one repair): 180 calls, USD 2.56 worst case. Wakes are capped separately: at most 40 calls and USD 0.05 checked before each wake; one wake can overshoot by at most 4 calls, so the wake spend is bounded by USD 0.107. Observed in ATIE-001: 77 calls, USD 0.2079 (USD 0.0027 per call). The owner sets the ceiling; the ledger refuses beyond it.

## Finding that needs a decision
The monitor sees far more events than a bounded batch can show: on synthetic data about 95% of queued events expire unseen unless the agent pulls them with the `events` tool (see `missed_or_dropped`). That is a design property, not a defect, but it means the agent sees a sample of what was observed. Options for the owner: accept; raise the batch size (costs tokens); add configured log-only kinds (done for `closed_inside_area`); define which kinds matter more.

## Remaining genuine blockers requiring owner decisions
1. Authorization for any ATIE-002A live run: id, USD and call ceiling, window, and unexposed data (all data through 2026-12-02 is exposed; 2022 and 2023 protected).
2. Target evidence is NOT enforced: the gate checks that `target_rationale_ar` exists and records whether the target is above every held high. A rationale such as 'twice the risk, my choice' passes. Decide whether to make it a mechanical test, and which.
3. Whether the event wake kinds and limits (30-minute gap, 3 per day, 8 per batch) are acceptable.
4. DeepSeek-authored independent knowledge examinations (recall, understanding, application) and a reviewer for rule-to-original links.
5. Lessons 6 onward and the voice messages (not authorized to transcribe).
6. Independent verification and approval before D-116 replaces any trend restriction.
7. Not decided and not done: push and merge of the branches (no push authorized).
