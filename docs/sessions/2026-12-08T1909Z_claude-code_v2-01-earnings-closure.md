---
type: agent-session
status: TESTED
---
# Session — 2026-12-08T1909Z / claude-code / v2-01 earnings rule and closure

- Branch / starting commit: tradinglab/v1-integration / df2d893
- Ending implementation commit: the commit containing this note (rule and tests first committed at 384b018)
- Objective and scope: owner D-128: earnings restriction, final V2-HYPOTHESIS-01 report, stop.
- Sources and configuration: teacher messages g#4765, 5705, 5953, 7445; public earnings calendar queried by date; company releases via search. V2 manifest unchanged.
- Dataset partition / leakage checks: 99 development stocks; 12-stock reserve not used or searched; sealed selection and case-set hashes unchanged.

## Completed work
- IMPLEMENTED and TESTED: causal earnings exit rule and report script.
- IMPLEMENTED: final report, correction notes (ERR-034), registries.
- UNVERIFIED: earnings dates of stocks not individually checked; release hours; one stock has no date.
- NOT INDEPENDENTLY VALIDATED: all financial figures.

## Evidence
- core: 206 tests OK, 1 skipped. practice: 10 OK. require_frozen OK.
- Actual cost: $0.00. No model examination, no order, no PTDP activation.
- Disclosure: 3 of 17 searched development stocks also supply a frozen case; no case information sent.

## Decisions and changes
[decision log](../../DECISION_LOG.md) D-128, [current state](../../CURRENT_STATE.md), [final report](../V2_01_FINAL_REPORT_2026-12-08.md).

## Unresolved issues and next executable action
Stopped. Open items are in the report, section 7. No further run without owner authorization.

## Closeout
No secrets or private data committed, no holdout used, no live execution, no push or merge. scripts/p0_and_8cases_inspect.py left untracked.
