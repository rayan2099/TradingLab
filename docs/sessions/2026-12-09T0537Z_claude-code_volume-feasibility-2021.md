---
type: agent-session
status: TESTED (synthetic); feasibility counts produced; no outcome computed
---
# Session — 2026-12-09T0537Z / claude-code / 2021 feasibility (D-134)

- Branch / starting commit: `tradinglab/v1-integration` / `9293cab`
- Ending commit: the commit that adds this note (local only, not pushed).
- Objective and scope: owner's supplemental rulings; outcome-blind 2021 counts and matching feasibility; no outcomes, no 2022 or 2023.
- Sources and configuration: local Parquet (warm-up and 2021 partitions only). No network, no model call.
- Dataset partition / leakage checks: loader reads only 2020 warm-up and 2021; blind code path tested with outcome functions replaced by errors; universe lists recomputed from data cut at each window end.

## Completed work
- TESTED: `python -m unittest core.test_volume_study core.test_volume_study_run core.test_volume_study_feasibility core.test_corporate_actions_check core.test_acquire_volume_study`.
- Found and fixed: a zero-volume division in the volume ratio (first run stopped before any result).
- Changed: uncertainty estimator (events and controls resampled together). Matching tolerances unchanged.

## Evidence
`docs/VOLUME_FEASIBILITY_2021_2026-12-09.md`. Private JSON, pickle of blind events and run log beside the data (not committed).

## Unresolved issues and next executable action
See [next actions](../../NEXT_ACTIONS.md).

## Closeout
No secrets or market data committed; no order; no PTDP activation; no push or merge. `scripts/p0_and_8cases_inspect.py` left untracked.
