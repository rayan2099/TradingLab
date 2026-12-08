---
type: agent-session
status: TESTED
---
# Session — 2026-12-08T1900Z / claude-code / v2-01-results

- Branch / starting commit: `tradinglab/v1-integration` (local only) / `61fc4e9`
- Ending implementation commit: `ef36553` (results); `a63f092` (research copy and frozen manifest)
- Objective and scope: owner authorization of 2026-12-08 18:03Z. Offline V2-HYPOTHESIS-01 comparison, no promotion.
- Sources and configuration: `docs/V2_HYPOTHESIS_01.md` §8, `docs/V2_01_MANIFEST.json` (`e233d59a8bbc`).
- Dataset partition / leakage checks: 99 development stocks to 2026-08-31; reserve and 22-stock validation overlap 0; 23 frozen days skipped; sealed hash `513e7936027b` and case-set hash `28fb7e3048e1` unchanged. Data is not independent.

## Completed work
- IMPLEMENTED, TESTED: research copy, outcome arithmetic, runner, report script, 23 tests.
- TESTED: parity with frozen V1, 0 differences on 347,568 closes.
- FAILED (found): enumeration prefilter bug, fixed before parity; stress scenario flaw (`ERR-033`, open).
- UNVERIFIED: profitability, methodological correctness, B002/B003 overlap. Nothing INDEPENDENTLY VALIDATED.

## Evidence
- `python -m unittest discover -s core -t .`: 190 OK, 1 skipped. `python -m unittest practice.test_practice`: 10 OK.
- Reproduce: see the end of `docs/V2_01_RESULTS_2026-12-08.md`. `require_frozen()` passes at the end of the session.
- No model inference for the experiment; `$0.00`. No grader.

## Decisions and changes
[Decision log](../../DECISION_LOG.md) `D-126`, [current state](../../CURRENT_STATE.md). After the freeze only the isolation test's allowed-file list changed, to admit the report script; no hashed file or parameter.

## Unresolved issues and next executable action
Stopped for the owner. Open: required trend timeframes, seller-zone significance, role of 2R. See `NEXT_ACTIONS.md`.

## Closeout
No market data, per-symbol results or secrets committed; no order, position, PTDP activation, merge or push; V1 files unchanged. `scripts/p0_and_8cases_inspect.py` stays untracked.
