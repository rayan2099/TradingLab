"""TL-ISSUE-003: the ONE authoritative rule-role registry and role vocabularies for the V1 decision contract.

Every component (output schema text, prompt examples, validation gate, documentation export) reads this module; none defines its own vocabulary.

Roles (host-owned; the model cannot change them)
  REQUIREMENT  MET | NOT_MET | INSUFFICIENT         must be MET for ENTER
  DISQUALIFIER PRESENT | ABSENT | INSUFFICIENT       must be demonstrably ABSENT for ENTER
  OBSERVATION  OBSERVED | NOT_OBSERVED | INSUFFICIENT | NA   context only: can neither qualify nor block an entry

Authority of a role entry (kept separate on purpose)
  TEACHER_DERIVED                    the condition comes from Abu Abdullah's material (the registry source document in evidence_v52.RULE_BY_ID)
  OWNER_ENGINEERING_RESTRICTION      an owner-approved V1 operational policy that the teacher did not state (for example the 2R clearance, the D-116 trend definition)
  ENGINEERING_READING_OPEN_POINT     the role is the project's engineering reading and still needs owner adjudication (docs/ERR023_INVESTIGATION_REPORT.md)
Rules of the evidence registry that V1 does not evaluate for an entry are registered explicitly as OBSERVATION with scope OUTSIDE_V1_ENTRY, so that
nothing is classified by a silent default.
"""
from __future__ import annotations

from typing import Any, Dict, Tuple

ROLES = ("REQUIREMENT", "DISQUALIFIER", "OBSERVATION")

ROLE_STATUSES: Dict[str, frozenset] = {
    "REQUIREMENT": frozenset({"MET", "NOT_MET", "INSUFFICIENT"}),
    "DISQUALIFIER": frozenset({"PRESENT", "ABSENT", "INSUFFICIENT"}),
    "OBSERVATION": frozenset({"OBSERVED", "NOT_OBSERVED", "INSUFFICIENT", "NA"}),
}
# What a passing ENTER needs from each role.
ENTER_PASSING_STATUS = {"REQUIREMENT": "MET", "DISQUALIFIER": "ABSENT"}

# id: (role, must_be_listed_for_enter, authority, scope, applicability, required_evidence, question)
_V1 = {
    "zone.broken_high": ("REQUIREMENT", True, "TEACHER_DERIVED", "V1_ENTRY", "always for the long fakey entry",
                         "zone BZ-n with broken_at, departed_at and htf_retested; the completed pattern's retest",
                         "Did the completed pattern retest an intact broken-high zone after its breakout?"),
    "pattern.fakey": ("REQUIREMENT", True, "TEACHER_DERIVED", "V1_ENTRY", "always", "PAT-FAKEY-1 (mother, inside bar, break, close above the mother high)",
                      "Is the bullish fakey complete (closed strictly above the mother high)?"),
    "method.stop": ("REQUIREMENT", True, "ENGINEERING_READING_OPEN_POINT", "V1_ENTRY",
                    "always; the stop at the pattern low is teacher-derived, the 3% ceiling is an owner engineering restriction", "PAT-FAKEY-1 observed_low and confirm_close",
                    "Is the stop at the pattern low and no more than 3% away?"),
    "zone.buyer": ("REQUIREMENT", False, "TEACHER_DERIVED", "V1_ENTRY", "always", "BZ-n", "Is there a buyer-side zone permitting a long?"),
    "zone.opposite": ("REQUIREMENT", False, "TEACHER_DERIVED", "V1_ENTRY", "when price has returned to an earlier buyer zone", "BZ-n",
                      "Has price returned to an earlier buyer zone?"),
    "method.entry": ("REQUIREMENT", False, "TEACHER_DERIVED", "V1_ENTRY", "always", "PAT-FAKEY-1 confirm_close", "Is the entry taken only after the pattern completed?"),
    "zone.downtrend": ("DISQUALIFIER", True, "OWNER_ENGINEERING_RESTRICTION", "V1_ENTRY",
                       "daily and 60m frames only (D-116 operational definition, not a teacher rule)", "htf_structure daily_trend and h1_trend",
                       "Is the daily or 60m chart in a downtrend?"),
    "zone.seller": ("DISQUALIFIER", True, "OWNER_ENGINEERING_RESTRICTION", "V1_ENTRY",
                    "a seller zone obstructs the entry (the 2R clearance is an owner engineering policy)", "SZ-n and opposing_facts",
                    "Is a seller zone obstructing this entry: entry inside it, it overlaps the buyer zone, or it is nearer than 2R? A seller zone farther away is ABSENT."),
    "zone.prior_high": ("DISQUALIFIER", False, "TEACHER_DERIVED", "V1_ENTRY", "entry price inside an unbroken previous-high zone", "SZ-n kind prior_high",
                        "Is the entry price inside an unbroken previous-high zone? A distant previous high is ABSENT."),
    "volume.below": ("DISQUALIFIER", False, "TEACHER_DERIVED", "V1_ENTRY", "after a rise, a close below a volume candle", "VOL-n",
                     "After a rise, did price close below a volume candle?"),
    "zone.uptrend": ("OBSERVATION", False, "TEACHER_DERIVED", "V1_ENTRY", "context only", "htf_structure",
                     "Are there higher highs and higher lows?"),
    "volume.definition": ("OBSERVATION", False, "TEACHER_DERIVED", "V1_ENTRY",
                          "his volume candle is a visual comparison with earlier candles, with no numeric class; it supports a zone, it is not independently an entry condition",
                          "VOL-n", "Is there a visibly high volume candle?"),
}

RULE_SEMANTICS: Dict[str, Tuple[str, bool]] = {rid: (v[0], v[1]) for rid, v in _V1.items()}
RULE_QUESTIONS: Dict[str, str] = {rid: v[6] for rid, v in _V1.items()}


def build_registry(rule_by_id: Dict[str, Any]) -> Dict[str, Dict[str, Any]]:
    """Registry entry for EVERY id of the evidence registry. Ids V1 does not evaluate are explicit OBSERVATIONs outside the V1 entry scope."""
    reg: Dict[str, Dict[str, Any]] = {}
    for rid, rule in sorted(rule_by_id.items()):
        src = (rule.get("source") or {}) if isinstance(rule, dict) else {}
        if rid in _V1:
            role, needed, auth, scope, appl, ev, q = _V1[rid]
        else:
            role, needed, auth, scope, appl, ev, q = ("OBSERVATION", False, "TEACHER_DERIVED", "OUTSIDE_V1_ENTRY",
                                                      "not evaluated by the V1 long fakey entry; may be listed as an observation only", "any", "")
        reg[rid] = {"rule_id": rid, "role": role, "must_be_listed_for_enter": needed, "authority": auth, "scope": scope, "applicability": appl,
                    "required_evidence": ev, "question": q, "allowed_statuses": sorted(ROLE_STATUSES[role]),
                    "passing_status_for_enter": ENTER_PASSING_STATUS.get(role), "source": {"document": src.get("document"), "locator": src.get("locator") or src.get("section")},
                    "term": rule.get("term") if isinstance(rule, dict) else None}
    return reg


def rule_role(rule_id: str) -> str:
    """Role of a registered rule. An unregistered id is an error here, never a silent default."""
    if rule_id in _V1:
        return _V1[rule_id][0]
    if rule_id in _OUTSIDE:
        return "OBSERVATION"
    raise KeyError(f"rule id {rule_id!r} is not in the rule-role registry")


_OUTSIDE: set = set()


def register_outside_scope(rule_ids) -> None:
    """Called once by the provider with every other id of the evidence registry."""
    _OUTSIDE.update(r for r in rule_ids if r not in _V1)
