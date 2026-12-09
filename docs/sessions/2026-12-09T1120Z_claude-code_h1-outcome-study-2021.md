---
type: agent-session
status: IMPLEMENTED and executed once on 2021; not independently validated
---
# Session — 2026-12-09T1120Z / claude-code / H1 outcome study (D-136)

- Branch / starting commit: `tradinglab/v1-integration` / `ba7bd69`
- Objective and scope: owner's authorization of one H1 outcome execution on 2021 development data only (A, B, C, high-only, mixed, comparable-range, original matching benchmark, capped and uncapped).
- Sources and configuration: local Parquet (2020 warm-up and 2021); frozen outcome definition; 10,000 resamples with weights refitted in each; no network, no model call, `$0.00`.
- Leakage checks: gate and dry run used no real outcomes; real assembly path checked against blind rows (no outcome printed); real run reproduced the blind event set exactly; 2022, 2023 not read.

## Completed work
- Pre-outcome gate (`scripts/volume_h1_gate.py`): primary keeps all events; 18.9% of high weight outside the comparable range.
- `core/volume_study_overlap.py`: added `infer_many` (several outcome vectors from one set of resamples) and a warm start for the logistic fit; unit tests unchanged and green.
- `scripts/volume_h1_study_2021.py`: the single run; about 3.6 hours.

## Evidence
`docs/VOLUME_H1_OUTCOME_RESULTS_2021_2026-12-09.md`. Raw JSON, outcome pickle and log are beside the data (not committed).

## Unresolved issues and next executable action
See [next actions](../../NEXT_ACTIONS.md): next milestone TL-INTEGRATION-01 per owner; H2, H3 suspended.

## Closeout
No secrets or market data committed; no order; no PTDP activation; no push or merge. `scripts/p0_and_8cases_inspect.py` left untracked.
