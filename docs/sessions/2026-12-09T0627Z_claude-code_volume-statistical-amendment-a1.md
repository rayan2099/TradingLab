---
type: agent-session
status: TESTED (synthetic); outcome-blind diagnostics produced; no outcome computed
---
# Session — 2026-12-09T0627Z / claude-code / statistical amendment A1 (D-135)

- Branch / starting commit: `tradinglab/v1-integration` / `fef9411`
- Objective and scope: owner's amendment message; overlap-weighted approach on 2021 development data only; outcome-blind diagnostics, zone variants, inference validation.
- Sources and configuration: local Parquet (2020 warm-up and 2021 only); no network, no model call.
- Leakage checks: blind rows have no outcome field; 2022 and 2023 not read; event counts reproduce D-134 exactly.

## Completed work
- TESTED: `python -m unittest discover -s core -t .`, `python -m unittest practice.test_practice`.
- Found and fixed: numerically singular four-cell model (damped Newton added); fixed-weights option of the bootstrap did not hold weights fixed; generalised four-cell overlap weights did not balance (replaced by a common-population calibration, reported as candidate).
- Synthetic validation of five interval methods; results in `registries/volume_inference_validation.json` (synthetic only).

## Evidence
`docs/VOLUME_STATISTICAL_AMENDMENT_A1_2026-12-09.md`, `docs/VOLUME_OVERLAP_FEASIBILITY_2021_2026-12-09.md`. Private JSON, pickle of blind events and logs beside the data (not committed).

## Unresolved issues and next executable action
See [next actions](../../NEXT_ACTIONS.md): owner decisions before any outcome analysis.

## Closeout
No secrets or market data committed; no order; no PTDP activation; no push or merge. `scripts/p0_and_8cases_inspect.py` left untracked.
