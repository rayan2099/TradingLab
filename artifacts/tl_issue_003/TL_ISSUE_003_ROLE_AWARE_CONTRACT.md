# TL-ISSUE-003 role-aware output contract (`v3_role_aware`)

Single authority: `core/rule_roles.py`. The schema text, prompt examples, gate and these docs read the same `ROLE_STATUSES`. Test `T01Vocabulary` fails if they drift.

| Role | Allowed statuses | Needed for ENTER (when listed or applicable) |
|---|---|---|
| REQUIREMENT | MET, NOT_MET, INSUFFICIENT | MET with evidence ids |
| DISQUALIFIER | PRESENT, ABSENT, INSUFFICIENT | ABSENT with evidence ids, or unlisted and host-verified clear |
| OBSERVATION | OBSERVED, NOT_OBSERVED, INSUFFICIENT, NA | none; never qualifies, never blocks |

Rules: the model's claimed role must equal the registry role (else `role_mismatch`); an unregistered rule id is refused; INSUFFICIENT, NA or NOT_MET are never converted to ABSENT; the model cannot downgrade a mandatory condition to an observation; a listed ABSENT that contradicts a host-verified "present" fact (D-116 structural trend, seller obstruction) blocks.

Registry: `TL_ISSUE_003_RULE_ROLE_REGISTRY.json` (47 ids: 12 evaluated V1 rules plus 35 OUTSIDE_V1_ENTRY observations). Mandatory for ENTER: zone.broken_high, pattern.fakey, method.stop (MET); zone.downtrend, zone.seller (ABSENT). `volume.definition` is an OBSERVATION; `volume.below` is a DISQUALIFIER and still blocks when PRESENT (tested, not generalised).

Extra v3 fields: `zone_assessment` {stage, zone_id, breakout/departure/retest evidence ids}; `uncertainty_basis` {kind, detail}; `supporting_knowledge_unit_ids` (+ optional `knowledge_citations` {unit_id, authority, quote}).

Zone stages: NONE, CANDIDATE_AREA, CONFIRMED_METHODOLOGICAL_ZONE, V1_QUALIFIED_BUYER_ZONE. ENTER needs V1_QUALIFIED_BUYER_ZONE backed by a host buyer zone of kind broken_high with broken_at, departed_at, htf_retested true, plus the three evidence id lists. Nothing is auto-classified.

Knowledge gate: each cited unit delivered or retrieved, authority identical to the unit's, quote verbatim in the unit text, unit ids not usable as rule or evidence ids, unknown delivered set fails closed. No quota; citing nothing is allowed. Abu Abdullah original (AA_ORIGINAL) stays distinct from derived or external units.

Uncertainty semantics, in order: confirmed disqualifier (PRESENT, host "present", BLOCKING condition) gives NO_TRADE even with other unknowns; else any unresolved material information (INSUFFICIENT requirement or disqualifier, UNCONFIRMED_PATTERN, INSUFFICIENT_HISTORY, UNDETERMINED_STRUCTURE, CONFLICTING_OBSERVATIONS, contradiction flag, host "unknown") gives ABSTAIN; else a NOT_MET requirement gives NO_TRADE; else ENTER is allowed. The gate may move a non-entering answer between NO_TRADE and ABSTAIN with a recorded reason. It never produces ENTER.
