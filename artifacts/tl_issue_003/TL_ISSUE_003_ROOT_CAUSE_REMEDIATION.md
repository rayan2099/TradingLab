# TL-ISSUE-003 root cause and remediation

Base: commit 32bf1d0 (contains 342203c). Branch `tl-issue-003/role-aware-contract`, worktree `~/TradingLab-Training/wt_tl_issue_003`. Nothing pushed.
Baseline (immutable, read only): run TL-ISSUE-002-LIVE-PILOT-20261210-001, deepseek-flash, 20 cases, 22 calls, $0.25004. Raw accuracy 75%, gated 50%, raw ENTER recall 6/7, gated 1/7.
Run id search: it appears only inside the committed pilot artifacts at 32bf1d0 (`artifacts/tl_issue_002_live_pilot/`, `docs/`, `registries/`). No other copy on the Mac outside git history and the other agent's worktree for `tl-issue-002/dataset-correction`, which I did not touch.

## The defect (verified in code, not assumed)
1. The developed path prompted with ONE status vocabulary (`MET | NOT_MET | INSUFFICIENT | NA`) for every rule, but the prompt also told the model that "NOT_MET" on a prohibition means the prohibition is absent. The contract contradicted itself.
2. The completeness gate rejected any ENTER with any NOT_MET or INSUFFICIENT item, regardless of whether the rule is a requirement, a disqualifier or a mere observation. Role-aware logic (`v2_polarity`) existed in `core/ai_decision_provider.py` but was not wired into the developed path.
3. `RULE_BY_ID` entries with no role silently defaulted to OBSERVATION, so an unclassified rule bypassed validation.
4. NO_TRADE and ABSTAIN had no defined meaning, so unresolved evidence was reported as a confirmed rejection.
5. No provenance, no candidate versus confirmed zone separation.

Pilot cause per rejected ENTER (original outputs, `TL_ISSUE_003_OFFLINE_REPLAY_RESULTS.json`):
| Case | Item that triggered the pilot rejection | Registry role | Why it was wrong or right |
|---|---|---|---|
| E02 | volume.definition = INSUFFICIENT | OBSERVATION | false rejection, an observation cannot block |
| E04 | zone.seller = NOT_MET (also zone.downtrend NA, zone.prior_high MET) | DISQUALIFIER | vocabulary error on a disqualifier: must stay blocked |
| E05 | volume.definition = INSUFFICIENT (zone.seller NA) | OBSERVATION and DISQUALIFIER | observation false rejection, plus zone.seller NA must stay blocked |
| E06 | zone.downtrend = NOT_MET (zone.seller NA) | DISQUALIFIER | vocabulary error on disqualifiers: must stay blocked |
| E07 | volume.definition = NOT_MET | OBSERVATION | false rejection |

## Modifications
- `core/rule_roles.py` (new): the only source of roles, statuses, questions. 12 evaluated V1 rules with authority (TEACHER_DERIVED, OWNER_ENGINEERING_RESTRICTION, ENGINEERING_READING_OPEN_POINT) and scope; `rule_role()` raises KeyError for unknown ids.
- `core/ai_decision_provider.py`: `CONTRACT_V3`, `format_ai_output_contract_v3`, `_evaluate_rules`, role-aware `_completeness_v2`, `_zone_stage_gate`, `_knowledge_gate`, `_uncertainty_semantics`, `validate_and_gate_ai_response(require_role_aware, delivered_knowledge, host_verified_absence)`, `build_ai_prompt(contract="role_aware")`. The developed provider uses it by default; `contract="legacy"` stays byte-identical for the frozen V1 comparator.
- `core/knowledge_loop.py`: records units shown through tool results (`retrieved_units`) for the citation gate.
- `core/role_aware_fixtures.py` (new): labelled v3 fixture helper (tests only).
- Tests: `core/test_role_aware_contract.py` (new, 40 tests); fixtures migrated in `core/test_ai_decision_provider.py`, `core/test_market_tools.py`, `core/test_rule_polarity.py`; gate scripts `scripts/perception_acceptance.py`, `scripts/knowledge_minimum_checks.py`, `scripts/knowledge_wiring_acceptance.py` now answer in the v3 contract.
- `scripts/tl_issue_003_offline_replay.py` (new): the replay.

## What was deliberately not weakened
Mandatory requirements, present disqualifiers, host-verified downtrend and seller facts, evidence-id checks, zone qualification, contradiction flags and fail-closed behaviour are unchanged or stricter. An out-of-vocabulary status on an OBSERVATION is a recorded non-blocking warning because an observation can neither qualify nor block. The same slip on a REQUIREMENT or DISQUALIFIER is a blocking error.

## Open points (not resolved by engineering)
- `method.stop` role and the 3% ceiling are an engineering reading of the source, flagged ENGINEERING_READING_OPEN_POINT.
- `zone.downtrend` and `zone.seller` as mandatory disqualifiers are owner engineering restrictions, not teacher-derived.
- Citation support is mechanical (delivered, authority, verbatim quote). Whether a cited unit semantically supports the claim is left to independent review.
- With the larger role-aware prompt, the frozen 9,000-token bound cannot hold the developed path (fails closed, no call). The developed path keeps the owner-approved 31,000.
