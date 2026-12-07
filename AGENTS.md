# TradingLab agent instructions

## Before any work
1. Inspect git status, current branch, HEAD, remote and open PRs. Do not assume main contains the latest runtime. Do not overwrite other agents' changes.
2. Read [TradingLab Home](TRADINGLAB_HOME.md), [mission](MASTER_MISSION.md), [handover](AGENT_HANDOVER.md), [current state](CURRENT_STATE.md), [next actions](NEXT_ACTIONS.md), [decision log](DECISION_LOG.md), [methodology integrity](METHODOLOGY_INTEGRITY_POLICY.md), [acceptance criteria](ACCEPTANCE_CRITERIA.md) and [risk policy](docs/RISK_POLICY.md).
3. Check actual commits and machine-readable evidence against the narrative. Mark stale or contradictory claims; reconcile with evidence rather than assuming newest prose is correct.
4. Read [benchmark partition](docs/BENCHMARK_PARTITION.md) and [experiment freeze](docs/EXPERIMENT_FREEZE.md) before touching evaluation data. Never access B003 answers for development. Preserve frozen runs; any tuning exposure reclassifies affected cases.
5. Select a bounded task, identify branch ownership, record expected outputs and test commands. Coordinate overlapping work; use separate branches for conflicting changes.

## Authority
Abu Abdullah's verified source material is the exclusive methodological authority. Preserve Arabic terms and provenance; separate observations, interpretations, hypotheses and operational risk controls. Model choice is empirical, not a permanent dependency. The owner must explicitly authorize purchases, paid AI inference budgets (default `$0.00` / offline in `core/ai_decision_provider.py`), protected-branch merges and any future live trading; live trading is currently disabled. See [V1 integration & audit](docs/V1_INTEGRATION_AND_AUDIT.md).

## During work
Keep secrets, private datasets, transcripts and images out of commits and logs. Do not introduce new rules without source support. Track evidence, exact configuration, model ID, data split, scoring independence, failures, uncertainty and actual costs. Do not count completion, tests or repeated charts as independent competence.

## Before handing off
Update CURRENT_STATE.md and NEXT_ACTIONS.md with verified progress, DECISION_LOG.md for decisions, and relevant research/exam/error/model registries. Add a session note using [template](docs/templates/AGENT_SESSION.md) to docs/sessions/ with UTC timestamp and unique agent/task suffix. Reference evidence and commits; do not duplicate benchmark records. Record remaining blockers, reproducible commands and next executable task. Use IMPLEMENTED, TESTED, INDEPENDENTLY VALIDATED, FAILED, UNVERIFIED, BLOCKED distinctly. Run tests appropriate to changes and report skipped checks. Commit documentation with work; leave branch clean or explicitly describe uncommitted work. See [Obsidian workflow](docs/OBSIDIAN_WORKFLOW.md).

## Mandatory pre-trade protocol
Read and apply [PTDP v1.0](docs/PRE_TRADE_DECISION_PROTOCOL.md) before recommending or executing any trade. Record the Arabic evidence report before advancing replay; respect approval and risk gates. The gate is `runtime/ptdp.py` ([README](runtime/README_PTDP.md)): `paper.Account.open_long` refuses to open anything without a permit from it, and every simulation must route its entries through it.
