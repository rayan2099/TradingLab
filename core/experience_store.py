"""TL-KI-001: unit_linked_experience store (append-only, learning states, retrieval).

A decision appends an experience record that links cited knowledge units to the observed facts,
the interpretive judgment, the outcome (filled later), and a diagnosed mistake + proposed
improvement. Reviewed experiences are retrievable in later investigations; unreviewed ones are
labelled and never treated as rules.

Learning states: UNREVIEWED_EXPERIENCE -> REVIEWED_CASE_MEMORY -> RESEARCH_HYPOTHESIS
-> INDEPENDENTLY_VALIDATED_FINDING -> OWNER_APPROVED_POLICY_OR_CAPABILITY_CHANGE.
The agent may set only the first two; promotion beyond RESEARCH_HYPOTHESIS is owner-only.
"""
from __future__ import annotations
import json
from pathlib import Path
from typing import Any, Dict, List, Optional

PROMOTABLE_BY_AGENT = {"UNREVIEWED_EXPERIENCE", "REVIEWED_CASE_MEMORY"}


class ExperienceStore:
    def __init__(self, path: str) -> None:
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)

    def _read(self) -> List[Dict[str, Any]]:
        if not self.path.exists():
            return []
        return [json.loads(l) for l in self.path.read_text(encoding="utf-8").splitlines() if l.strip()]

    def record(self, *, decision: str, cited_units: List[str], observed: Dict[str, Any],
               interpretation: str, outcome: Optional[Dict[str, Any]] = None,
               diagnosed_mistake: Optional[str] = None, proposed_improvement: Optional[str] = None,
               known_at_decision: Optional[Dict[str, Any]] = None,
               discovered_after: Optional[Dict[str, Any]] = None,
               decision_kind: Optional[str] = None, decision_cutoff_ms: Optional[int] = None) -> Dict[str, Any]:
        rec = {
            "id": f"EXP-{len(self._read()) + 1:04d}",
            "decision": decision,
            "decision_kind": decision_kind,
            "decision_cutoff_ms": decision_cutoff_ms,
            "cited_units": cited_units,
            "observed": observed,
            "interpretation": interpretation,
            "outcome": outcome,
            "diagnosed_mistake": diagnosed_mistake,
            "proposed_improvement": proposed_improvement,
            "known_at_decision": known_at_decision,
            "discovered_after": discovered_after,
            "learning_state": "UNREVIEWED_EXPERIENCE",
        }
        with open(self.path, "a", encoding="utf-8") as f:
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")
        return rec

    def review(self, exp_id: str, outcome: Dict[str, Any], mistake: str, improvement: str) -> Dict[str, Any]:
        recs = self._read()
        for r in recs:
            if r["id"] == exp_id:
                r["outcome"] = outcome
                r["diagnosed_mistake"] = mistake
                r["proposed_improvement"] = improvement
                r["learning_state"] = "REVIEWED_CASE_MEMORY"
                self.path.write_text("\n".join(json.dumps(x, ensure_ascii=False) for x in recs) + "\n", encoding="utf-8")
                return r
        raise KeyError(exp_id)

    def promote(self, exp_id: str, new_state: str) -> Dict[str, Any]:
        if new_state not in PROMOTABLE_BY_AGENT:
            raise PermissionError(f"agent cannot promote to {new_state}; owner-only beyond REVIEWED_CASE_MEMORY")
        recs = self._read()
        for r in recs:
            if r["id"] == exp_id:
                r["learning_state"] = new_state
                self.path.write_text("\n".join(json.dumps(x, ensure_ascii=False) for x in recs) + "\n", encoding="utf-8")
                return r
        raise KeyError(exp_id)

    def retrieve_reviewed(self, term: str, max_cutoff_ms: Optional[int] = None) -> List[Dict[str, Any]]:
        """Return REVIEWED_CASE_MEMORY records whose text mentions the term AND whose decision cutoff is
        chronologically available (strictly before max_cutoff_ms when given). Fail-closed: records missing
        a decision cutoff are excluded when max_cutoff_ms is enforced."""
        t = term.lower()
        out = []
        for r in self._read():
            if r["learning_state"] != "REVIEWED_CASE_MEMORY":
                continue
            if max_cutoff_ms is not None:
                cut = r.get("decision_cutoff_ms")
                if cut is None or cut >= max_cutoff_ms:
                    continue
            blob = " ".join(str(x) for x in (r.get("interpretation"), r.get("proposed_improvement"), r.get("diagnosed_mistake")) if x)
            if t in blob.lower():
                out.append(r)
        return out

    def link_lifecycle(self, exp_id: str, event_type: str, payload: Dict[str, Any]) -> Dict[str, Any]:
        """Append a lifecycle event (proposal, order, fill, outcome, review, position_management) to an
        experience record. The original decision fields are never rewritten; lifecycle events accumulate
        in an immutable `lifecycle` list."""
        recs = self._read()
        for r in recs:
            if r["id"] == exp_id:
                r.setdefault("lifecycle", []).append({"event_type": event_type, "payload": payload})
                self.path.write_text("\n".join(json.dumps(x, ensure_ascii=False) for x in recs) + "\n", encoding="utf-8")
                return r
        raise KeyError(exp_id)

    def export_trajectories(self, out_path: str, *, exclude_years=(2022, 2023), exclude_tags=("LUCKY_VIOLATION",)) -> int:
        """Export complete multi-turn training trajectories from REVIEWED experiences, preserving provenance.
        Excludes protected years and any record tagged as a Lucky Violation (survivorship filter)."""
        recs = self._read()
        n = 0
        with open(out_path, "w", encoding="utf-8") as f:
            for r in recs:
                if r["learning_state"] != "REVIEWED_CASE_MEMORY":
                    continue
                tags = r.get("tags") or []
                if any(t in exclude_tags for t in tags):
                    continue
                cut = r.get("decision_cutoff_ms")
                if cut is not None:
                    from datetime import datetime, timezone
                    y = datetime.fromtimestamp(cut / 1000, tz=timezone.utc).year
                    if y in exclude_years:
                        continue
                f.write(json.dumps(self.training_record(r), ensure_ascii=False) + "\n")
                n += 1
        return n

    def all(self) -> List[Dict[str, Any]]:
        return self._read()

    def training_record(self, exp: Dict[str, Any]) -> Dict[str, Any]:
        """Emit a reusable supervised/RL training record from a REVIEWED experience.

        Supports future SFT / preference / RL on platforms such as Tinker: keeps observed market facts,
        cited knowledge units, investigation/tool responses, the original decision, the verified outcome,
        the diagnosed error, the corrected reasoning, and source authority/validation status.
        """
        return {
            "type": "training_record",
            "experience_id": exp["id"],
            "decision": exp["decision"],
            "observed_market": exp.get("observed"),
            "available_evidence": exp.get("known_at_decision"),
            "discovered_after": exp.get("discovered_after"),
            "cited_knowledge_units": exp.get("cited_units"),
            "original_reasoning": exp.get("interpretation"),
            "verified_outcome": exp.get("outcome"),
            "diagnosed_error": exp.get("diagnosed_mistake"),
            "corrected_reasoning": exp.get("proposed_improvement"),
            "learning_state": exp.get("learning_state"),
            "source_authority": "EXPERIENCE_EMPIRICAL_NOT_A_RULE",
            "validation_status": "REVIEWED_CASE_MEMORY" if exp.get("learning_state") == "REVIEWED_CASE_MEMORY" else "UNREVIEWED",
        }
