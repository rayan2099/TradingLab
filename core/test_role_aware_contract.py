"""TL-ISSUE-003 acceptance tests (offline, $0.00): one role-aware contract, rule-role registry, role-aware gate, knowledge provenance, zone stages, uncertainty semantics.
All fixtures are LABELLED FIXTURES; none of this measures model performance."""
from __future__ import annotations

import copy
import json
import unittest
from datetime import date

from core import ai_decision_provider as adp
from core import rule_roles as RR
from core.ai_decision_provider import (CONTRACT_V3, RULE_BY_ID, RULE_ROLE_REGISTRY, ROLE_STATUSES, UNCERTAINTY_KINDS, ZONE_STAGES, build_ai_prompt, build_blinded_ai_payload,
                                       format_ai_output_contract_v3, validate_and_gate_ai_response)
from core.deterministic_engine import evaluate_v1_setup
from core.test_structural_trend import stub_facts
from core.test_v1_integration import _build_synthetic_fakey_market

AR = "قرار مبني على منطقة مشتري سليمة ونموذج فاكي مكتمل ووقف خسارة محدد وفق المنهجية المعتمدة دون أي مانع."
UNIT = {"MASTER.TEACHER-STOP-002": {"authority": "AA_ORIGINAL", "text": "الوقف عند أدنى نقطة بين المرجع والإغلاق المؤكد في النموذج"},
        "MASTER.DERIVED-001": {"authority": "AA_DERIVED", "text": "ملخص مشتق من المصدر الأصلي لقاعدة الوقف"}}


def _env(obj):
    return json.dumps({"model": "t", "choices": [{"finish_reason": "stop", "message": {"content": json.dumps(obj, ensure_ascii=False)}}]}, ensure_ascii=False)


class Base(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        mkt, cut = _build_synthetic_fakey_market("R1", start=date(2026, 4, 1))
        cls.frames = mkt.causal_frames(cut)
        cls.blinded = build_blinded_ai_payload("R-1", cls.frames, cut, ltf_frame=15)
        cls.obs = evaluate_v1_setup("R1", cls.frames, cut, ltf_frame=15)
        assert cls.obs.status == "QUALIFIED"
        cls.bz = cls.blinded["buyer_zones"][0]

    def good(self):
        b = self.blinded
        pat = b["completed_pattern"]
        bz = self.bz["evidence_id"]
        sz = b["seller_zones"][0]["evidence_id"] if b["seller_zones"] else None
        item = lambda rid, st, eids=None: {"rule_id": rid, "role": RULE_ROLE_REGISTRY[rid]["role"], "status": st, "evidence_ids": eids or [], "basis": "b"}
        return {
            "contract_version": CONTRACT_V3,
            "verified_observations": {"htf_structure": "up", "buyer_zone_id": bz, "seller_zone_id": sz, "pattern_id": "PAT-FAKEY-1", "volume_assessment": "n"},
            "methodological_interpretation": {"htf_context_summary": "a", "zone_quality_assessment": "b", "pattern_context_assessment": "c"},
            "mandatory_rule_evaluation": [item("zone.broken_high", "MET", [bz]), item("pattern.fakey", "MET", ["PAT-FAKEY-1"]), item("method.stop", "MET", ["PAT-FAKEY-1"]),
                                          item("zone.downtrend", "ABSENT", ["MKT-OBS"]), item("zone.seller", "ABSENT", [sz or "MKT-OBS"]), item("volume.definition", "NA")],
            "opposing_evidence": [], "disqualifying_conditions": [], "contradiction_check": {"has_contradiction": False, "notes": "ok"},
            "decision": "ENTER", "supporting_evidence_ids": [bz, "PAT-FAKEY-1"], "supporting_rule_ids": ["zone.broken_high", "pattern.fakey", "method.stop"],
            "proposed_levels": {"entry": float(pat["confirm_close"]), "stop": float(pat["observed_low"]), "target": None}, "explanation_ar": AR,
            "zone_assessment": {"stage": "V1_QUALIFIED_BUYER_ZONE", "zone_id": bz, "breakout_evidence_ids": [bz], "departure_evidence_ids": [bz], "retest_evidence_ids": [bz]},
            "uncertainty_basis": {"kind": "NONE", "detail": "resolved"}, "supporting_knowledge_unit_ids": [], "knowledge_citations": [],
        }

    def run_(self, obj, blinded=None, obs=None, facts="default", delivered=None, **kw):
        host = stub_facts() if facts == "default" else facts
        return validate_and_gate_ai_response(_env(obj), blinded or self.blinded, obs or self.obs, require_role_aware=True, host_facts=host,
                                             delivered_knowledge=delivered if delivered is not None else {}, **kw)

    def item(self, obj, rid):
        return next((i for i in obj["mandatory_rule_evaluation"] if i["rule_id"] == rid), None)

    def setst(self, obj, rid, st):
        it = self.item(obj, rid)
        if it is None:
            obj["mandatory_rule_evaluation"].append({"rule_id": rid, "role": RULE_ROLE_REGISTRY[rid]["role"], "status": st, "evidence_ids": ["MKT-OBS"], "basis": "x"})
        else:
            it["status"] = st
        return obj


class T01Vocabulary(Base):
    def test_schema_prompt_and_gate_share_one_vocabulary(self):
        txt = format_ai_output_contract_v3()
        for role, sts in ROLE_STATUSES.items():
            for st in sts:
                self.assertIn(st, txt, f"{role}:{st} missing from the contract text")
        self.assertIs(adp.ROLE_STATUSES, RR.ROLE_STATUSES)                      # the gate reads the same object as the contract text
        self.assertEqual(ROLE_STATUSES["OBSERVATION"], frozenset({"OBSERVED", "NOT_OBSERVED", "INSUFFICIENT", "NA"}))
        p = build_ai_prompt(self.blinded, contract="role_aware")
        self.assertIn("v3_role_aware", p)
        self.assertIn("NOT_OBSERVED", p)
        self.assertNotIn('"status": "MET"|"NOT_MET"|"INSUFFICIENT"|"NA"', p)     # the single contradictory legacy vocabulary is not in the developed prompt
        for rid, v in RULE_ROLE_REGISTRY.items():
            self.assertEqual(set(v["allowed_statuses"]), set(ROLE_STATUSES[v["role"]]))

    def test_legacy_prompt_is_byte_identical_and_labelled_legacy(self):
        self.assertEqual(build_ai_prompt(self.blinded), build_ai_prompt(self.blinded, contract="legacy"))
        self.assertIn('"status": "MET"|"NOT_MET"|"INSUFFICIENT"|"NA"', build_ai_prompt(self.blinded))
        with self.assertRaises(ValueError):
            build_ai_prompt(self.blinded, contract="other")


class T02OptionalObservations(Base):
    def test_good_fixture_enters(self):
        res, rep = self.run_(self.good())
        self.assertEqual(rep.errors, ())
        self.assertEqual(res.decision, "ENTER")

    def test_observation_insufficient_or_not_observed_does_not_block(self):
        for rid, sts in (("volume.definition", ("INSUFFICIENT", "NOT_OBSERVED", "OBSERVED", "NA")), ("zone.uptrend", ("INSUFFICIENT", "OBSERVED", "NA"))):
            for st in sts:
                obj = self.setst(self.good(), rid, st)
                res, rep = self.run_(obj)
                self.assertEqual(res.decision, "ENTER", f"{rid}={st}: {rep.errors}")

    def test_observation_that_contradicts_a_host_verified_fact_is_flagged_by_the_trend_gate_not_by_its_role(self):
        # D-116 trend gate (not a role rule): claiming zone.uptrend NOT_OBSERVED while every frame has confirmed upward structure is a false factual claim.
        res, rep = self.run_(self.setst(self.good(), "zone.uptrend", "NOT_OBSERVED"))
        self.assertIn("trend", rep.entailment_gates)
        self.assertEqual(rep.entailment_gates["trend"]["verdict"], "contradicts")
        self.assertEqual(rep.entailment_gates["completeness"]["verdict"], "ok")      # the role-aware completeness gate itself does not object

    def test_out_of_vocabulary_observation_status_is_a_warning_not_a_bypass(self):
        obj = self.setst(self.good(), "volume.definition", "MET")
        res, rep = self.run_(obj)
        self.assertEqual(res.decision, "ENTER")
        self.assertIn("observation warnings", rep.entailment_gates["completeness"]["detail"])

    def test_volume_definition_is_an_observation_and_volume_below_is_not(self):
        self.assertEqual(RULE_ROLE_REGISTRY["volume.definition"]["role"], "OBSERVATION")
        self.assertFalse(RULE_ROLE_REGISTRY["volume.definition"]["must_be_listed_for_enter"])
        self.assertEqual(RULE_ROLE_REGISTRY["volume.below"]["role"], "DISQUALIFIER")
        self.assertEqual([r for r, v in RULE_ROLE_REGISTRY.items() if r.startswith("volume.") and v["scope"] == "V1_ENTRY"], ["volume.below", "volume.definition"])
        res, _ = self.run_(self.setst(self.good(), "volume.below", "PRESENT"))
        self.assertNotEqual(res.decision, "ENTER")                              # the exception is not generalised to genuinely mandatory volume conditions


class T03T04Mandatory(Base):
    def test_failed_or_unverified_requirements_block(self):
        for rid in ("zone.broken_high", "pattern.fakey", "method.stop"):
            for st in ("NOT_MET", "INSUFFICIENT"):
                res, _ = self.run_(self.setst(self.good(), rid, st))
                self.assertNotEqual(res.decision, "ENTER", f"{rid}={st}")

    def test_present_disqualifier_blocks_and_gives_no_trade(self):
        for rid in ("zone.downtrend", "zone.seller", "zone.prior_high", "volume.below"):
            res, rep = self.run_(self.setst(self.good(), rid, "PRESENT"), facts=stub_facts())
            self.assertEqual(res.decision, "NO_TRADE", f"{rid}: {rep.override_reason}")

    def test_blocking_disqualifying_condition_and_contradiction_block(self):
        o = self.good()
        o["disqualifying_conditions"] = [{"code": "X", "severity": "BLOCKING", "detail": "x"}]
        self.assertNotEqual(self.run_(o)[0].decision, "ENTER")
        o = self.good()
        o["contradiction_check"] = {"has_contradiction": True, "notes": "x"}
        self.assertNotEqual(self.run_(o)[0].decision, "ENTER")

    def test_missing_mandatory_requirement_is_not_satisfied(self):
        o = self.good()
        o["mandatory_rule_evaluation"] = [i for i in o["mandatory_rule_evaluation"] if i["rule_id"] != "pattern.fakey"]
        self.assertNotEqual(self.run_(o)[0].decision, "ENTER")

    def test_requirement_without_evidence_ids_is_not_accepted(self):
        o = self.good()
        self.item(o, "zone.broken_high")["evidence_ids"] = []
        self.assertNotEqual(self.run_(o)[0].decision, "ENTER")


class T05T06T07Bypass(Base):
    def test_unknown_mandatory_condition_is_not_treated_as_satisfied(self):
        # a disqualifier the host cannot verify (no structural facts) is never accepted as absent, listed or not
        o = self.good()
        o["mandatory_rule_evaluation"] = [i for i in o["mandatory_rule_evaluation"] if i["rule_id"] != "zone.downtrend"]
        res, rep = self.run_(o, facts=stub_facts(daily="UNDETERMINED", h1="UNDETERMINED"))
        self.assertNotEqual(res.decision, "ENTER")
        res2, _ = self.run_(self.setst(self.good(), "zone.downtrend", "ABSENT"), facts=stub_facts(daily="UNDETERMINED", h1="UNDETERMINED"))
        self.assertNotEqual(res2.decision, "ENTER")

    def test_insufficient_na_not_met_never_become_absent(self):
        for rid in ("zone.downtrend", "zone.seller"):
            for st in ("INSUFFICIENT", "NA", "NOT_MET", "MET", "OBSERVED"):
                res, rep = self.run_(self.setst(self.good(), rid, st))
                self.assertNotEqual(res.decision, "ENTER", f"{rid}={st}")
        for st in ("ABSENT", "PRESENT", "NA", "OBSERVED"):                      # invalid role vocabulary on a requirement
            self.assertNotEqual(self.run_(self.setst(self.good(), "pattern.fakey", st))[0].decision, "ENTER", st)

    def test_malformed_role_status_gives_clear_error_and_safe_unresolved_decision(self):
        res, rep = self.run_(self.setst(self.good(), "zone.seller", "NOT_MET"))
        self.assertIn("status_NOT_MET_invalid_for_DISQUALIFIER", rep.entailment_gates["completeness"]["detail"])
        self.assertEqual(res.decision, "ABSTAIN")                                # unresolved, never ENTER, never a confirmed rejection

    def test_role_downgrade_is_refused(self):
        for rid, fake_role, st in (("pattern.fakey", "OBSERVATION", "NOT_OBSERVED"), ("volume.below", "OBSERVATION", "OBSERVED"), ("zone.seller", "OBSERVATION", "OBSERVED")):
            o = self.good()
            it = self.item(o, rid) or {"rule_id": rid, "evidence_ids": ["MKT-OBS"], "basis": "x"}
            if it not in o["mandatory_rule_evaluation"]:
                o["mandatory_rule_evaluation"].append(it)
            it.update(role=fake_role, status=st)
            self.assertNotEqual(self.run_(o)[0].decision, "ENTER", rid)

    def test_conflicting_duplicate_items_block(self):
        o = self.good()
        o["mandatory_rule_evaluation"].append({"rule_id": "pattern.fakey", "role": "REQUIREMENT", "status": "NOT_MET", "evidence_ids": ["MKT-OBS"], "basis": "x"})
        self.assertNotEqual(self.run_(o)[0].decision, "ENTER")

    def test_role_alone_cannot_hide_a_present_host_fact(self):
        res, _ = self.run_(self.good(), facts=stub_facts(daily="ESTABLISHED_DOWN"))
        self.assertNotEqual(res.decision, "ENTER")                               # model says ABSENT, host structure says downtrend


class T08UnknownRules(Base):
    def test_unknown_rule_id_cannot_bypass(self):
        o = self.good()
        o["mandatory_rule_evaluation"].append({"rule_id": "zone.made_up", "role": "OBSERVATION", "status": "OBSERVED", "evidence_ids": ["MKT-OBS"], "basis": "x"})
        res, _ = self.run_(o)
        self.assertNotEqual(res.decision, "ENTER")
        o = self.good()
        o["supporting_rule_ids"].append("zone.made_up")
        self.assertNotEqual(self.run_(o)[0].decision, "ENTER")

    def test_registry_covers_every_evidence_rule_explicitly(self):
        self.assertEqual(set(RULE_ROLE_REGISTRY), set(RULE_BY_ID))
        for rid, v in RULE_ROLE_REGISTRY.items():
            for k in ("rule_id", "role", "authority", "scope", "applicability", "required_evidence", "allowed_statuses", "source"):
                self.assertIn(k, v, f"{rid}:{k}")
            self.assertIn(v["authority"], ("TEACHER_DERIVED", "OWNER_ENGINEERING_RESTRICTION", "ENGINEERING_READING_OPEN_POINT"))
        with self.assertRaises(KeyError):
            RR.rule_role("zone.made_up")
        self.assertEqual(RULE_ROLE_REGISTRY["zone.seller"]["authority"], "OWNER_ENGINEERING_RESTRICTION")
        self.assertEqual(RULE_ROLE_REGISTRY["pattern.fakey"]["authority"], "TEACHER_DERIVED")


class T09Knowledge(Base):
    def cite(self, uid="MASTER.TEACHER-STOP-002", authority="AA_ORIGINAL", quote="الوقف عند أدنى نقطة"):
        o = self.good()
        o["supporting_knowledge_unit_ids"] = [uid]
        o["knowledge_citations"] = [{"unit_id": uid, "authority": authority, "quote": quote}]
        return o

    def test_valid_citation_passes_and_no_quota(self):
        self.assertEqual(self.run_(self.cite(), delivered=UNIT)[0].decision, "ENTER")
        self.assertEqual(self.run_(self.good(), delivered=UNIT)[0].decision, "ENTER")      # citing nothing is allowed

    def test_unknown_or_undelivered_unit_blocks(self):
        self.assertNotEqual(self.run_(self.cite("MASTER.NOPE"), delivered=UNIT)[0].decision, "ENTER")

    def test_authority_misidentified_blocks(self):
        res, rep = self.run_(self.cite(authority="AA_DERIVED"), delivered=UNIT)
        self.assertNotEqual(res.decision, "ENTER")
        self.assertIn("authority_misidentified", rep.entailment_gates["knowledge"]["detail"])
        res, rep = self.run_(self.cite("MASTER.DERIVED-001", "AA_ORIGINAL", "ملخص مشتق"), delivered=UNIT)   # derived compilation passed off as his own words
        self.assertNotEqual(res.decision, "ENTER")

    def test_quote_must_be_in_the_unit(self):
        self.assertNotEqual(self.run_(self.cite(quote="نص غير موجود في الوحدة"), delivered=UNIT)[0].decision, "ENTER")

    def test_citation_cannot_be_verified_without_a_delivered_set(self):
        o = self.cite()
        res, _ = validate_and_gate_ai_response(_env(o), self.blinded, self.obs, require_role_aware=True, host_facts=stub_facts(), delivered_knowledge=None)
        self.assertNotEqual(res.decision, "ENTER")

    def test_unit_ids_cannot_be_used_as_rule_or_evidence_ids(self):
        o = self.good()
        o["supporting_rule_ids"].append("MASTER.TEACHER-STOP-002")
        self.assertNotEqual(self.run_(o, delivered=UNIT)[0].decision, "ENTER")
        o = self.good()
        o["supporting_knowledge_unit_ids"] = ["BZ-1"]
        self.assertNotEqual(self.run_(o, delivered=UNIT)[0].decision, "ENTER")


class T10ZoneStages(Base):
    def test_candidate_never_masquerades_as_v1_zone(self):
        for stage in ("NONE", "CANDIDATE_AREA", "CONFIRMED_METHODOLOGICAL_ZONE"):
            o = self.good()
            o["zone_assessment"]["stage"] = stage
            self.assertNotEqual(self.run_(o)[0].decision, "ENTER", stage)

    def test_v1_claim_needs_host_zone_with_breakout_departure_retest(self):
        o = self.good()
        o["zone_assessment"]["zone_id"] = "BZ-99"
        self.assertNotEqual(self.run_(o)[0].decision, "ENTER")
        o = self.good()
        for k in ("breakout_evidence_ids", "departure_evidence_ids", "retest_evidence_ids"):
            bad = self.good()
            bad["zone_assessment"][k] = []
            self.assertNotEqual(self.run_(bad)[0].decision, "ENTER", k)
        b2 = copy.deepcopy(self.blinded)
        b2["buyer_zones"][0]["htf_retested"] = False
        self.assertNotEqual(self.run_(self.good(), blinded=b2)[0].decision, "ENTER")
        b3 = copy.deepcopy(self.blinded)
        b3["buyer_zones"][0]["broken_at"] = None
        self.assertNotEqual(self.run_(self.good(), blinded=b3)[0].decision, "ENTER")

    def test_stage_vocabulary_is_closed(self):
        o = self.good()
        o["zone_assessment"]["stage"] = "VALID_BUYER_ZONE"
        self.assertNotEqual(self.run_(o)[0].decision, "ENTER")
        self.assertEqual(set(ZONE_STAGES), {"NONE", "CANDIDATE_AREA", "CONFIRMED_METHODOLOGICAL_ZONE", "V1_QUALIFIED_BUYER_ZONE"})


class T11Uncertainty(Base):
    def non_enter(self, decision, kind, mutate=None, facts="default"):
        o = self.good()
        o["decision"] = decision
        o["uncertainty_basis"] = {"kind": kind, "detail": "x"}
        o["proposed_levels"] = {"entry": None, "stop": None, "target": None}
        (mutate or (lambda x: None))(o)
        return self.run_(o, facts=facts)

    def test_confirmed_absence_of_pattern_all_resolved_is_no_trade(self):
        m = lambda o: self.setst(o, "pattern.fakey", "NOT_MET")
        res, _ = self.non_enter("NO_TRADE", "CONFIRMED_REQUIREMENT_NOT_MET", m)
        self.assertEqual(res.decision, "NO_TRADE")
        self.assertFalse(res.parsed_model_response.gate_overrode_ai)
        res, rep = self.non_enter("ABSTAIN", "NONE", m)                          # nothing is unresolved: ABSTAIN would be forced uncertainty
        self.assertEqual(res.decision, "NO_TRADE")

    def test_unconfirmed_pattern_status_is_abstain_not_rejection(self):
        m = lambda o: self.setst(o, "pattern.fakey", "INSUFFICIENT")
        res, rep = self.non_enter("NO_TRADE", "UNCONFIRMED_PATTERN", m)
        self.assertEqual(res.decision, "ABSTAIN")
        self.assertIn("uncertainty_semantics", rep.override_reason)
        self.assertEqual(self.non_enter("ABSTAIN", "UNCONFIRMED_PATTERN", m)[0].decision, "ABSTAIN")

    def test_insufficient_history_and_undetermined_structure_abstain(self):
        m = lambda o: self.setst(o, "zone.downtrend", "INSUFFICIENT")
        self.assertEqual(self.non_enter("NO_TRADE", "INSUFFICIENT_HISTORY", m)[0].decision, "ABSTAIN")
        undetermined = stub_facts(daily="UNDETERMINED", h1="UNDETERMINED")
        res, _ = self.non_enter("NO_TRADE", "UNDETERMINED_STRUCTURE", None, facts=undetermined)
        self.assertEqual(res.decision, "ABSTAIN")

    def test_pattern_absent_with_undetermined_htf_is_abstain_pilot_a02_a05_shape(self):
        m = lambda o: self.setst(o, "pattern.fakey", "NOT_MET")
        res, _ = self.non_enter("NO_TRADE", "CONFIRMED_REQUIREMENT_NOT_MET", m, facts=stub_facts(daily="UNDETERMINED", h1="UNDETERMINED"))
        self.assertEqual(res.decision, "ABSTAIN")                                # no confirmed disqualifier and unresolved required evidence

    def test_conflicting_observations_abstain(self):
        res, _ = self.non_enter("NO_TRADE", "CONFLICTING_OBSERVATIONS")
        self.assertEqual(res.decision, "ABSTAIN")
        o = self.good()
        o["contradiction_check"] = {"has_contradiction": True, "notes": "x"}
        o["decision"], o["uncertainty_basis"] = "NO_TRADE", {"kind": "CONFLICTING_OBSERVATIONS", "detail": "x"}
        self.assertEqual(self.run_(o)[0].decision, "ABSTAIN")

    def test_confirmed_disqualifier_is_no_trade_despite_unknowns_and_abstain_is_corrected(self):
        def m(o):
            self.setst(o, "zone.seller", "PRESENT")
            self.setst(o, "pattern.fakey", "INSUFFICIENT")                       # other unknowns do not soften a confirmed disqualifier
        res, _ = self.non_enter("NO_TRADE", "CONFIRMED_DISQUALIFIER", m)
        self.assertEqual(res.decision, "NO_TRADE")
        res, rep = self.non_enter("ABSTAIN", "CONFIRMED_DISQUALIFIER", m)
        self.assertEqual(res.decision, "NO_TRADE")
        self.assertFalse(res.decision == "ENTER")

    def test_irrelevant_missing_information_does_not_force_abstention(self):
        res, _ = self.non_enter("NO_TRADE", "IRRELEVANT_MISSING", lambda o: self.setst(o, "zone.seller", "PRESENT"))
        self.assertEqual(res.decision, "NO_TRADE")
        res, _ = self.non_enter("ABSTAIN", "IRRELEVANT_MISSING")                 # everything resolved and clear: ABSTAIN is unjustified (and ENTER is never produced from it)
        self.assertNotEqual(res.decision, "ENTER")

    def test_basis_must_match_the_evaluation(self):
        res, rep = self.non_enter("NO_TRADE", "CONFIRMED_DISQUALIFIER")          # claims a disqualifier that is not PRESENT
        self.assertNotEqual(res.decision, "ENTER")
        self.assertEqual(rep.entailment_gates["uncertainty"]["verdict"], "overclaim")
        self.assertEqual(set(UNCERTAINTY_KINDS) - {"NONE"}, {"CONFIRMED_DISQUALIFIER", "CONFIRMED_REQUIREMENT_NOT_MET", "UNCONFIRMED_PATTERN", "INSUFFICIENT_HISTORY",
                                                             "UNDETERMINED_STRUCTURE", "CONFLICTING_OBSERVATIONS", "IRRELEVANT_MISSING"})

    def test_invalid_enter_with_unresolved_information_becomes_abstain_never_enter(self):
        o = self.setst(self.good(), "pattern.fakey", "INSUFFICIENT")
        res, _ = self.run_(o)
        self.assertEqual(res.decision, "ABSTAIN")
        o = self.setst(self.good(), "zone.seller", "PRESENT")
        self.assertEqual(self.run_(o)[0].decision, "NO_TRADE")


class T12T13Preserved(unittest.TestCase):
    def test_frozen_files_unchanged_from_the_verified_base(self):
        import subprocess
        from pathlib import Path
        repo = Path(__file__).resolve().parents[1]
        # git blob ids at the verified base (commit 32bf1d0 before the 2026-12-13 path scrub rewrote history). Pinned, so the check needs no commit and works on any clone.
        frozen = {
            "core/deterministic_engine.py": "8e51660791c43c156573aa69802b8a8128605dad",
            "core/structural_trend.py": "8ad752e80c2f5b7003805c5ed183b2f030d0b42b",
            "core/zone_verifier.py": "defe6c2aad8139a1ecd73c5647d0b468587fa1f1",
            "core/decision_turn_guard.py": "04cdb264a369a12ec645aaf3a4a0012219e30e79",
            "scripts/v1_paper_trader.py": "944dd82af8783bcd981a319d3f1a5802527826ab",
            "runtime/ptdp.py": "d775ed5bd0b941bde8a1197c0d11a312adedcd11",
            "artifacts/tl_issue_002_live_pilot/TL_ISSUE_002_RAW_MODEL_RESPONSES.jsonl": "cf9640f37a87b7106b2f5534b58cc5f8b207afdf",
            "artifacts/tl_issue_002_live_pilot/TL_ISSUE_002_LIVE_PILOT_RESULTS.json": "297ff8f3606a8294964a617f208cf039b04a94f9",
            "registries/TL_ISSUE_002_CORRECTED_PILOT_DATASET.json": "4355c687c42022eb92d3b7ce725b6f7f6f681dd5",
            "scripts/run_tl_issue_002_live_pilot.py": "634e605948244177ad6407bd3d1e9f7bc7bee3b5",
            "scripts/score_tl_issue_002_live_pilot.py": "52aeb8f18defaeed27c3b2774b0b744c39261a91",
        }
        # the two pilot artifacts are kept on disk but deliberately untracked (model responses): absent only on a fresh clone, checked whenever present
        local_only = {f for f in frozen if f.startswith("artifacts/")}
        def blob(f):
            r = subprocess.run(["git", "hash-object", f], capture_output=True, text=True, cwd=repo)
            return r.stdout.strip() if r.returncode == 0 else None
        if not (repo / ".git").exists():
            self.skipTest("not a git checkout")
        changed = [f for f, h in frozen.items() if not (f in local_only and not (repo / f).exists()) and blob(f) != h]
        self.assertEqual(changed, [], "frozen or baseline files changed")

    def test_legacy_provider_path_keeps_the_frozen_prompt_and_9000(self):
        from core.ai_decision_provider import AIDecisionProvider
        p = AIDecisionProvider(allow_network=False, perception=False, legacy_perception_ack="TL-ISSUE-003 comparator check")
        self.assertEqual((p._contract, p.max_input_tokens), ("legacy", 9000))
        d = AIDecisionProvider(allow_network=False)
        self.assertEqual((d._contract, d.perception), ("role_aware", True))


if __name__ == "__main__":
    unittest.main()
