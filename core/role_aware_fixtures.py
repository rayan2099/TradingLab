"""TL-ISSUE-003 test helpers: build role-aware v3 payloads. Labelled FIXTURES: they exercise the contract and validator, they are not model performance."""
from __future__ import annotations

import copy
from typing import Any, Dict

from core.ai_decision_provider import CONTRACT_V3, RULE_BY_ID, rule_role


def v3_from_legacy(payload: Dict[str, Any], kind: str = "UNCONFIRMED_PATTERN") -> Dict[str, Any]:
    """Wrap a legacy single-vocabulary payload as a v3 payload (roles added; statuses re-expressed in the role vocabulary only where the meaning is unambiguous)."""
    q = copy.deepcopy(payload)
    q["contract_version"] = CONTRACT_V3
    for it in q.get("mandatory_rule_evaluation", []):
        if it.get("rule_id") in RULE_BY_ID:
            it["role"] = rule_role(it["rule_id"])
    q.setdefault("zone_assessment", {"stage": "NONE", "zone_id": None, "breakout_evidence_ids": [], "departure_evidence_ids": [], "retest_evidence_ids": []})
    q.setdefault("uncertainty_basis", {"kind": kind, "detail": "fixture"})
    q.setdefault("supporting_knowledge_unit_ids", [])
    q.setdefault("knowledge_citations", [])
    return q
