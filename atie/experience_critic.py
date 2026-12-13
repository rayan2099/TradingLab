"""GTC-001: offline experience critic — independent 2x2 Process-vs-Outcome reviewer.

Reviews an experience along two orthogonal axes (process quality, outcome quality) without using
profitability as evidence of methodological validity. Output is capped at REVIEWED_CASE_MEMORY;
the critic cannot promote into RESEARCH_HYPOTHESIS or beyond (owner-only).
"""
from __future__ import annotations
from typing import Any, Dict, Tuple


def assess_2x2(experience: Dict[str, Any]) -> Dict[str, Any]:
    """Return {process: good|bad|unresolved, outcome: good|bad|unresolved, classification, note}.

    Process is judged on evidence sufficiency and rule-following; outcome is judged on the recorded
    fill/exit facts. Absence of a diagnosed error is NEVER treated as proof of validity.
    """
    proc = "unresolved"
    evidence = experience.get("known_at_decision") or {}
    investigated = bool(experience.get("observed")) or bool(evidence)
    if investigated and experience.get("cited_units"):
        proc = "good"
    elif experience.get("diagnosed_mistake"):
        proc = "bad"

    outcome = "unresolved"
    out = experience.get("outcome")
    if isinstance(out, dict):
        if out.get("pnl") is not None:
            outcome = "good" if out["pnl"] > 0 else "bad"          # "verified" says the fact was checked, not that it was favourable
        elif out.get("verified"):
            outcome = "good"

    # Classification: outcome NEVER retroactively validates process.
    if proc == "good" and outcome == "good":
        cls = "REVIEWED_CASE_MEMORY"      # process good + outcome good -> reliable guidance
    elif proc == "good" and outcome == "bad":
        cls = "REVIEWED_CASE_MEMORY"      # process good + adverse outcome -> still a valid process lesson (loss not a defect)
    elif proc == "bad":
        cls = "REVIEWED_CASE_MEMORY"      # diagnosed process defect -> corrected reasoning only
    else:
        cls = "UNREVIEWED_EXPERIENCE"     # cannot resolve process or outcome -> stays unreviewed

    return {"process": proc, "outcome": outcome, "classification": cls,
            "note": "absence of a diagnosed error is not proof of validity; outcome is not evidence of methodological correctness"}


class ExperienceCritic:
    """Independent (offline, $0) reviewer. Never promotes beyond REVIEWED_CASE_MEMORY."""

    def review(self, experience: Dict[str, Any]) -> Dict[str, Any]:
        a = assess_2x2(experience)
        if a["classification"] == "REVIEWED_CASE_MEMORY" and experience.get("diagnosed_mistake"):
            return {**a, "cap": "REVIEWED_CASE_MEMORY"}
        return a

    def promote(self, *args, **kwargs) -> None:
        raise PermissionError("ExperienceCritic is offline and cannot promote beyond REVIEWED_CASE_MEMORY")
