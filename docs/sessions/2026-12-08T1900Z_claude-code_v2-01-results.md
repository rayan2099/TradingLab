# Agent session: V2-HYPOTHESIS-01 experiment (2026-12-08T1900Z, claude-code, v2-01-results)

- **Authorization:** owner, 2026-12-08 18:03Z. Offline only, `$0.00`.
- **Branch:** `tradinglab/v1-integration`, local only, not pushed.
- **IMPLEMENTED / TESTED:** `core/v2_hypothesis.py`, `core/v2_outcomes.py`, `scripts/v2_prepare.py`, `scripts/v2_experiment.py`, `scripts/v2_report.py`, 23 tests. Core suite 190 OK (1 skipped), practice 10 OK.
- **Evidence:** parity 0 differences; manifest `e233d59a8bbc` (`a63f092`); report `docs/V2_01_RESULTS_2026-12-08.md`.
- **FAILED / found:** enumeration prefilter bug (fixed before parity); stress scenario flaw (`ERR-033`, OPEN).
- **UNVERIFIED:** anything about profitability or methodological correctness; B002/B003 overlap with the added stocks.
- **Changed after the freeze:** only the isolation test's allowed-file list, to admit the report script. No hashed file or parameter.
- **Models / cost:** no inference calls for the experiment, `$0.00`.
- **Next:** stopped for the owner; see `NEXT_ACTIONS.md`.
- **Left untracked on purpose:** `scripts/p0_and_8cases_inspect.py`.
- **Closeout:** no market data, per-symbol results or secrets committed; sealed and case-set hashes unchanged; no order, position, PTDP activation, merge or push; V1 files unchanged.
