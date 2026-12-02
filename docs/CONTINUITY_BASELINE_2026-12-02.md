# Continuity audit — 2026-12-02

Repository inspected at PR #8 head c9f65e07cd3ce0f63bc20d08df5f71f4ab9a9094. PR #8 was open and reported not mergeable at inspection. This note does not certify experiment results.

The canonical CURRENT_STATE, NEXT_ACTIONS and AGENT_HANDOVER still contain older baseline claims (188/196 tests, missing key and unmeasured semantic accuracy); later files exist, including registries/b001_stage_b.json, registries/b001_arch_compare.json, runtime/zones.py and scripts/stage_b.py. Reconcile canonical summaries against these artifacts and actual runtime verification before relying on old blockers.

Owner's latest direction: DeepSeek may continue development, but runtime model selection must be empirical; compare alternatives under identical conditions before committing to an intelligence provider. MASTER_MISSION's original DeepSeek preference is historical context and should be reconciled with this direction in the decision log. Preserve the teacher's methodology, frozen holdouts and real-money prohibition.

Next priority: verify reported experiments, complete perception and compiled-convention experiments, and benchmark alternative models without contaminating B002/B003. Do not report scores as independently verified until evidence supports that claim.
