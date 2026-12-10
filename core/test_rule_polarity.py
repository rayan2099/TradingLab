"""ERR-023: polarity-aware rule-evaluation contract (v2) regression tests (offline, $0.00)."""
from __future__ import annotations

import copy
import json
import unittest
from datetime import date
from unittest import mock

from core import ai_decision_provider as adp
from core.ai_decision_provider import (
    CONTRACT_V2,
    build_blinded_ai_payload,
    format_ai_output_contract_v2,
    validate_and_gate_ai_response,
)
from core.deterministic_engine import evaluate_v1_setup
from core.role_b_file_exchange import validate_compact_packet_safety
from core.test_v1_integration import _build_synthetic_fakey_market

AR = "قرار مبني على منطقة مشتري سليمة ونموذج فاكي مكتمل ووقف خسارة محدد وفق المنهجية المعتمدة دون أي مانع."


def _env(obj):
    return json.dumps({"model": "t", "choices": [{"finish_reason": "stop", "message": {"content": json.dumps(obj, ensure_ascii=False)}}]}, ensure_ascii=False)


class PolarityTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        mkt, cut = _build_synthetic_fakey_market("P1", start=date(2026, 4, 1))
        cls.frames = mkt.causal_frames(cut)
        cls.blinded = build_blinded_ai_payload("P-1", cls.frames, cut, ltf_frame=15)
        cls.obs = evaluate_v1_setup("P1", cls.frames, cut, ltf_frame=15)
        assert cls.obs.status == "QUALIFIED"
        dmkt, dcut = _build_synthetic_fakey_market("P2", start=date(2026, 3, 1), downtrend_htf=True)
        cls.dblinded = build_blinded_ai_payload("P-2", dmkt.causal_frames(dcut), dcut, ltf_frame=15)
        cls.dobs = evaluate_v1_setup("P2", dmkt.causal_frames(dcut), dcut, ltf_frame=15)

    def _good(self, blinded=None):
        b = blinded or self.blinded
        pat = b["completed_pattern"]
        bz = b["buyer_zones"][0]["evidence_id"] if b["buyer_zones"] else "MKT-OBS"
        sz = b["seller_zones"][0]["evidence_id"] if b["seller_zones"] else None
        item = lambda rid, role, st, eids=None: {"rule_id": rid, "role": role, "status": st, "evidence_ids": eids or [], "basis": "b"}
        return {
            "contract_version": CONTRACT_V2,
            "verified_observations": {"htf_structure": "up", "buyer_zone_id": bz, "seller_zone_id": sz, "pattern_id": "PAT-FAKEY-1", "volume_assessment": "n"},
            "methodological_interpretation": {"htf_context_summary": "a", "zone_quality_assessment": "b", "pattern_context_assessment": "c"},
            "mandatory_rule_evaluation": [
                item("zone.broken_high", "REQUIREMENT", "MET", [bz]),
                item("pattern.fakey", "REQUIREMENT", "MET", ["PAT-FAKEY-1"]),
                item("method.stop", "REQUIREMENT", "MET", ["PAT-FAKEY-1"]),
                item("zone.downtrend", "DISQUALIFIER", "ABSENT", ["MKT-OBS"]),
                item("zone.seller", "DISQUALIFIER", "ABSENT", [sz or "MKT-OBS"]),
                item("volume.definition", "OBSERVATION", "NA"),
            ],
            "opposing_evidence": [],
            "disqualifying_conditions": [],
            "contradiction_check": {"has_contradiction": False, "notes": "ok"},
            "decision": "ENTER",
            "supporting_evidence_ids": [bz, "PAT-FAKEY-1"],
            "supporting_rule_ids": ["zone.broken_high", "pattern.fakey", "method.stop"],
            "proposed_levels": {"entry": float(pat["confirm_close"]), "stop": float(pat["observed_low"]), "target": None},
            "explanation_ar": AR,
        }

    def _run(self, obj, blinded=None, obs=None, **kw):
        if kw.get("require_contract_v2") and "host_facts" not in kw:
            # Validator-mechanics stub (D-116): explicit structure matching the fixture's intent.
            from core.test_structural_trend import stub_facts  # noqa: PLC0415
            kw["host_facts"] = stub_facts("ESTABLISHED_DOWN") if blinded is self.dblinded else stub_facts()
        return validate_and_gate_ai_response(_env(obj), blinded or self.blinded, obs or self.obs, **kw)

    def _set(self, obj, rid, status=None, drop=False):
        items = obj["mandatory_rule_evaluation"]
        for it in list(items):
            if it["rule_id"] == rid:
                if drop:
                    items.remove(it)
                else:
                    it["status"] = status
        return obj

    # --- core semantics -------------------------------------------------
    def test_all_requirements_met_and_disqualifiers_absent_enters(self):
        res, rep = self._run(self._good(), require_contract_v2=True)
        self.assertEqual(rep.errors, ())
        self.assertEqual(res.decision, "ENTER")

    def test_absent_disqualifier_does_not_block_err023_scenario(self):
        obj = self._good()
        self._set(obj, "zone.downtrend", "ABSENT")
        _, rep = self._run(obj)
        self.assertEqual(rep.entailment_gates["completeness"]["verdict"], "ok")

    def test_present_disqualifier_blocks_enter(self):
        obj = self._good()
        self._set(obj, "zone.seller", "PRESENT")
        res, rep = self._run(obj)
        self.assertEqual(rep.entailment_gates["completeness"]["verdict"], "contradicts")
        self.assertEqual(res.decision, "NO_TRADE")

    def test_unsatisfied_requirement_blocks_enter(self):
        obj = self._good()
        self._set(obj, "pattern.fakey", "NOT_MET")
        res, rep = self._run(obj)
        self.assertIn(rep.entailment_gates["completeness"]["verdict"], ("contradicts",))
        self.assertEqual(res.decision, "NO_TRADE")

    def test_insufficient_evidence_never_qualifies(self):
        for rid, st in (("zone.downtrend", "INSUFFICIENT"), ("method.stop", "INSUFFICIENT")):
            obj = self._good()
            self._set(obj, rid, st)
            res, rep = self._run(obj)
            self.assertNotEqual(rep.entailment_gates["completeness"]["verdict"], "ok", rid)
            self.assertEqual(res.decision, "NO_TRADE", rid)

    def test_missing_mandatory_evaluation_never_qualifies(self):
        for rid in ("zone.downtrend", "zone.broken_high"):
            obj = self._good()
            self._set(obj, rid, drop=True)
            res, rep = self._run(obj)
            self.assertEqual(rep.entailment_gates["completeness"]["verdict"], "overclaim", rid)
            self.assertEqual(res.decision, "NO_TRADE", rid)

    def test_unsupported_enter_with_empty_rule_list(self):
        obj = self._good()
        obj["mandatory_rule_evaluation"] = []
        res, rep = self._run(obj)
        self.assertEqual(res.decision, "NO_TRADE")
        self.assertEqual(rep.entailment_gates["completeness"]["verdict"], "overclaim")

    def test_observation_cannot_qualify_or_block(self):
        obj = self._good()
        self._set(obj, "volume.definition", "NOT_OBSERVED")
        _, rep = self._run(obj)
        self.assertEqual(rep.entailment_gates["completeness"]["verdict"], "ok")
        only_obs = self._good()
        only_obs["mandatory_rule_evaluation"] = [it for it in only_obs["mandatory_rule_evaluation"] if it["rule_id"] == "volume.definition"]
        res, _ = self._run(only_obs)
        self.assertEqual(res.decision, "NO_TRADE")

    # --- contradictions / vocabulary / roles ----------------------------
    def test_legacy_met_not_met_invalid_for_disqualifier_under_v2(self):
        for st in ("MET", "NOT_MET"):
            obj = self._good()
            self._set(obj, "zone.downtrend", st)
            res, rep = self._run(obj)
            self.assertEqual(rep.entailment_gates["completeness"]["verdict"], "overclaim", st)
            self.assertEqual(res.decision, "NO_TRADE")

    def test_model_cannot_redefine_role(self):
        obj = self._good()
        for it in obj["mandatory_rule_evaluation"]:
            if it["rule_id"] == "zone.downtrend":
                it["role"] = "REQUIREMENT"
        _, rep = self._run(obj)
        self.assertEqual(rep.entailment_gates["completeness"]["verdict"], "overclaim")

    def test_conflicting_duplicate_rule_statuses_contradict(self):
        obj = self._good()
        obj["mandatory_rule_evaluation"].append({"rule_id": "zone.downtrend", "role": "DISQUALIFIER", "status": "PRESENT", "evidence_ids": [], "basis": "x"})
        _, rep = self._run(obj)
        self.assertEqual(rep.entailment_gates["completeness"]["verdict"], "contradicts")

    def test_absent_declared_against_observed_downtrend_contradicts(self):
        obj = self._good(self.dblinded)
        res, rep = self._run(obj, blinded=self.dblinded, obs=self.dobs)
        self.assertEqual(rep.entailment_gates["completeness"]["verdict"], "contradicts")
        self.assertEqual(res.decision, "NO_TRADE")

    def test_no_trade_with_present_disqualifier_is_consistent(self):
        obj = self._good(self.dblinded)
        obj["decision"] = "NO_TRADE"
        self._set(obj, "zone.downtrend", "PRESENT")
        obj["proposed_levels"] = {"entry": None, "stop": None, "target": None}
        res, rep = self._run(obj, blinded=self.dblinded, obs=self.dobs)
        self.assertEqual(rep.entailment_gates["completeness"]["verdict"], "ok")
        self.assertEqual(res.decision, "NO_TRADE")

    # --- generality (no per-rule hardcoding) ----------------------------
    def test_polarity_logic_is_table_driven(self):
        sem = dict(adp.RULE_SEMANTICS)
        sem["volume.below"] = ("DISQUALIFIER", True)
        with mock.patch.object(adp, "RULE_SEMANTICS", sem):
            obj = self._good()
            obj["mandatory_rule_evaluation"].append({"rule_id": "volume.below", "role": "DISQUALIFIER", "status": "ABSENT", "evidence_ids": ["MKT-OBS"], "basis": "x"})
            _, rep = self._run(obj)
            self.assertEqual(rep.entailment_gates["completeness"]["verdict"], "ok")
            self._set(obj, "volume.below", "PRESENT")
            _, rep = self._run(obj)
            self.assertEqual(rep.entailment_gates["completeness"]["verdict"], "contradicts")

    def test_unlisted_registry_rules_default_to_observation(self):
        self.assertEqual(adp.rule_role("pattern.engulf_bull"), "OBSERVATION")

    # --- unknown / unsupported / fail-closed ----------------------------
    def _item(self, rid, status):
        return {"rule_id": rid, "role": adp.rule_role(rid), "status": status, "evidence_ids": ["MKT-OBS"], "basis": "x"}

    def test_insufficient_optional_disqualifier_blocks_enter(self):
        for rid in ("zone.prior_high", "volume.below"):
            obj = self._good()
            obj["mandatory_rule_evaluation"].append(self._item(rid, "INSUFFICIENT"))
            res, _ = self._run(obj)
            self.assertEqual(res.decision, "NO_TRADE", rid)

    def test_absent_cannot_rest_on_unknown_htf_trend(self):
        blinded = copy.deepcopy(self.blinded)
        blinded["htf_structure"]["daily_trend"] = {"dir": "insufficient"}
        res, rep = self._run(self._good(), blinded=blinded)
        self.assertEqual(rep.entailment_gates["completeness"]["verdict"], "overclaim")
        self.assertEqual(res.decision, "NO_TRADE")

    def test_absent_seller_contradicted_by_near_seller_fact(self):
        blinded = copy.deepcopy(self.blinded)
        blinded["opposing_facts"]["rr_to_nearest_seller"] = 1.2
        res, rep = self._run(self._good(), blinded=blinded)
        self.assertEqual(rep.entailment_gates["completeness"]["verdict"], "contradicts")
        self.assertEqual(res.decision, "NO_TRADE")

    def test_passing_status_without_evidence_is_unsupported(self):
        for rid in ("zone.broken_high", "zone.downtrend"):
            obj = self._good()
            for it in obj["mandatory_rule_evaluation"]:
                if it["rule_id"] == rid:
                    it["evidence_ids"] = []
            res, rep = self._run(obj)
            self.assertEqual(rep.entailment_gates["completeness"]["verdict"], "overclaim", rid)
            self.assertEqual(res.decision, "NO_TRADE", rid)

    def test_no_rule_status_pair_loosens_enter(self):
        """Over the whole registry: negative or unknown statuses never survive an ENTER."""
        statuses = ("MET", "NOT_MET", "INSUFFICIENT", "NA", "PRESENT", "ABSENT", "OBSERVED", "NOT_OBSERVED")
        passing = {"REQUIREMENT": {"MET"}, "DISQUALIFIER": {"ABSENT"}, "OBSERVATION": set(statuses)}   # TL-ISSUE-003: an observation can neither qualify nor block: INSUFFICIENT is valid, and an out-of-vocabulary status is a recorded non-blocking warning
        for rid in adp.RULE_BY_ID:
            for status in statuses:
                obj = self._good()
                self._set(obj, rid, drop=True)
                obj["mandatory_rule_evaluation"].append(self._item(rid, status))
                res, _ = self._run(obj)
                role, needed = adp.RULE_SEMANTICS.get(rid, ("OBSERVATION", False))
                want = "ENTER" if status in passing[role] else "NO_TRADE"
                self.assertEqual(res.decision, want, f"{rid}={status}")

    def test_every_v1_rule_is_classified_with_a_question(self):
        self.assertLessEqual(set(adp.V1_METHODOLOGY_RULE_IDS), set(adp.RULE_SEMANTICS))
        self.assertEqual(set(adp.RULE_SEMANTICS), set(adp.RULE_QUESTIONS))

    def test_correct_abstain_is_preserved(self):
        obj = self._good()
        obj["decision"] = "ABSTAIN"
        obj["proposed_levels"] = {"entry": None, "stop": None, "target": None}
        self._set(obj, "zone.broken_high", "INSUFFICIENT")
        res, rep = self._run(obj, require_contract_v2=True)
        self.assertEqual(rep.errors, ())
        self.assertEqual(res.decision, "ABSTAIN")

    def test_deterministic_rejection_still_overrides_a_clean_v2_enter(self):
        res, rep = self._run(self._good(), obs=self.dobs)
        self.assertEqual(rep.errors, ())
        self.assertEqual(res.decision, "NO_TRADE")
        self.assertTrue(rep.gate_overrode_ai)

    def test_v2_contract_passes_packet_leak_check(self):
        validate_compact_packet_safety({"cutoff_ms": 1, "nested_schema": format_ai_output_contract_v2()}, 1)

    # --- compatibility / safeguards -------------------------------------
    def test_require_contract_v2_rejects_unversioned_response(self):
        obj = self._good()
        del obj["contract_version"]
        res, rep = self._run(obj, require_contract_v2=True)
        self.assertTrue(any(e.startswith("contract_version_missing") for e in rep.errors))
        self.assertEqual(res.decision, "NO_TRADE")

    def test_legacy_v1_behaviour_unchanged(self):
        obj = self._good()
        del obj["contract_version"]
        for it in obj["mandatory_rule_evaluation"]:
            it.pop("role", None)
            it["status"] = {"ABSENT": "NOT_MET", "NA": "NA"}.get(it["status"], it["status"])
        res, rep = self._run(obj)
        self.assertIn("NOT_MET/INSUFFICIENT", rep.entailment_gates["completeness"]["detail"])
        self.assertEqual(res.decision, "NO_TRADE")

    def test_numerical_verification_still_enforced_under_v2(self):
        obj = self._good()
        obj["proposed_levels"]["stop"] = obj["proposed_levels"]["entry"] * 0.9
        res, rep = self._run(obj)
        self.assertEqual(res.decision, "NO_TRADE")
        self.assertIn(rep.entailment_gates["levels"]["verdict"], ("contradicts",))

    def test_v2_contract_text_documents_semantics(self):
        txt = format_ai_output_contract_v2()
        for s in ("v2_polarity", "DISQUALIFIER", "PRESENT", "ABSENT", "REQUIREMENT", "OBSERVATION", "rule_roles="):
            self.assertIn(s, txt)


if __name__ == "__main__":
    unittest.main()
