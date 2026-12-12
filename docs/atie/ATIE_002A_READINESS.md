---
type: readiness
status: TESTED offline with scripted fixtures. NOT a live run. UNVERIFIED: real-model behaviour, semantic relevance of delivered knowledge, financial performance.
date: 2026-12-12
---
# ATIE-002A readiness (offline)

Reproduce: `PYTHONDONTWRITEBYTECODE=1 .venv/bin/python scripts/atie_002a_readiness.py` (writes `artifacts/atie_002a_readiness/READINESS.json`: ids, counts, hashes, no knowledge text, no vendor data).

Integrated code commit: see the thread report and `READINESS.json` field `integrated_commit` (the commit the script ran on; evidence and docs commits follow it).

## Results (scripted agent, 6 synthetic symbols, 30 sessions, 20 scheduled ticks)
- Monitoring coverage: 4,524 of 4,524 symbol-bars observed (100%); 0 read errors.
- Events: 6,610 observed, 4,167 unique queued (2,443 duplicate or log-only), 165 delivered, 58 investigated, 0 qualified, 0 executed (the scripted agent never proposes an entry).
- Wakes: 11 wakes, 22 calls, between ticks only; 15 deferred by the 30-minute gap, 14 by the daily cap, 0 blocked by budget.
- Latency (discovery to first investigation): median 0 min, max 45 min, n = 58. All 58 investigations event-assisted; none agent-initiated in this scripted scenario.
- Missed or not processed: 4,002 expired unseen, 0 evicted, 107 delivered but not investigated, 0 budget-blocked. Every event ends in exactly one disposition (tested).
- Model requests contained: event batches (159 event items across 22 wake requests plus scheduled reviews), market candle answers (31), area-history answers (15), and 8 knowledge units of which 3 were Abu Abdullah's verbatim Arabic (`AA_ORIGINAL`, text identical to the library); the other 5 were project compilations labelled as such. Whether those 3 passages are relevant to the question was NOT judged.
- Mechanical entry and risk results: gross R below 2.0 refused, 2.05 and 3.0 accepted, net below gross, config cannot be loosened (`test_rr_policy`); the risk limits above asserted in the brief and by `test_atie` and `test_preflight` (gap through stop, drawdown halt latch, 3% stop ruling, PTDP permit chain). Exposure and aggregate-risk limits are enforced by `PortfolioGuard` and asserted only through the config tighten-only test, not by a dedicated scenario test: UNVERIFIED by scenario.
- Tests: 109 ATIE and knowledge tests, 392 core tests, runtime and practice suites: all OK.

## Maximum execution cost (calculation, not a run)
Worst case per call: 31,000 input tokens x USD 0.30/M + 4,096 output x USD 1.20/M = USD 0.014215. A 5-session window has about 30 scheduled ticks, at most 6 calls each (4 tool rounds, decision, one repair): 180 calls, USD 2.56 worst case. Wakes are capped separately: at most 40 calls and USD 0.05 checked before each wake; one wake can overshoot by at most 4 calls, so the wake spend is bounded by USD 0.107. Observed in ATIE-001: 77 calls, USD 0.2079 (USD 0.0027 per call). The owner sets the ceiling; the ledger refuses beyond it.

## Finding that needs a decision
The monitor sees far more events than a bounded batch can show: on synthetic data about 96% of queued events expire unseen unless the agent pulls them with the `events` tool. That is a design property, not a defect, but it means the agent sees a sample of what was observed. Options for the owner: accept; raise the batch size (costs tokens); add configured log-only kinds (done for `closed_inside_area`); define which kinds matter more.

## Remaining genuine blockers requiring owner decisions
1. Authorization for any ATIE-002A live run: id, USD and call ceiling, window, and unexposed data (all data through 2026-12-02 is exposed; 2022 and 2023 protected).
2. Whether the target-evidence rule stays a recorded fact or becomes a mechanical test, and what test.
3. Whether the event wake kinds and limits (30-minute gap, 3 per day, 8 per batch) are acceptable.
4. DeepSeek-authored independent knowledge examinations (recall, understanding, application) and a reviewer for rule-to-original links.
5. Lessons 6 onward and the voice messages (not authorized to transcribe).
6. Independent verification and approval before D-116 replaces any trend restriction.
7. Not decided and not done: push and merge of the branches (no push authorized).
