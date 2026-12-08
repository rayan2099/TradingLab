# Session: SMR continuation and attribution audit (`D-119`)
- **UTC:** 2026-12-08. Branch `tradinglab/v1-integration`, freeze commit `6e22d81`. 3 Sonnet 5.5 calls on the subscription; `$0.00` extra.
- **IMPLEMENTED + TESTED:** call-budget handling and diagnostics in the research runner. `core` 140 (1 skip), `practice` 40, `research/remediation` 5, `runtime` 295 (4 skips) before the freeze; the `terminal` suite was not rerun.
- **Commands:** `python scripts/run_dev_research_01_smr.py rehearse`; `... freeze`; `... run --authorized` (refuses to run twice).
- **FAILED (observed):** missed 15m fakey (`ERR-027`); one invalid JSON output.
- **UNVERIFIED:** `finish_step` refusal with a live model; revisiting; any model competence.
- **BLOCKED:** independent labels; owner call on `g#17014` exclusions.
- **Not touched:** V1, frozen results, B003, sealed evaluation selection contents, PTDP, orders. `scripts/p0_and_8cases_inspect.py` left untracked.
