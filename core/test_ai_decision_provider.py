"""Offline unit & integration tests for core/ai_decision_provider.py ($0.00 spend)."""
from __future__ import annotations

import json
import sys
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from datetime import date
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
for p in (str(REPO_ROOT), str(REPO_ROOT / "runtime"), str(REPO_ROOT / "practice"), str(REPO_ROOT / "scripts")):
    if p not in sys.path:
        sys.path.insert(0, p)

from core.ai_decision_provider import (  # noqa: E402
    AIDecisionProvider,
    BudgetReservationLedger,
    InferenceAuthorizationError,
    OfflineReplayTransport,
    PROPOSED_INFERENCE_SPEC,
    build_ai_prompt,
    build_blinded_ai_payload,
    parse_deepseek_response,
    run_scored_examination,
    validate_ai_entailment,
    validate_preflight_contract,
)
from core.qualification_scorer import (  # noqa: E402
    evaluate_offline_semantic_suite,
    score_qualification_run,
)
from core.deterministic_engine import evaluate_v1_setup  # noqa: E402
from core.test_v1_integration import _build_synthetic_fakey_market, _daily_bar, _full_15m_session  # noqa: E402
from v1_paper_trader import CausalSymbolData, run_v1_paper_session  # noqa: E402


def _envelope(payload_obj: dict) -> str:
    return json.dumps({"choices": [{"message": {"content": json.dumps(payload_obj, ensure_ascii=False)}}]}, ensure_ascii=False)


def _valid_ai_payload(
    decision: str = "ENTER",
    *,
    contradiction: bool = False,
    extra_rules=None,
    extra_ev=None,
    explanation_ar=None,
    proposed_levels=None,
    pattern_met: bool = True,
) -> dict:
    return {
        "verified_observations": {
            "htf_structure": "مسار صاعد على اليومي مع قمة مخترقة",
            "buyer_zone_id": "BZ-1",
            "seller_zone_id": None,
            "pattern_id": "PAT-FAKEY-1" if pattern_met else None,
            "volume_assessment": "ترتيب كميات عادي",
        },
        "methodological_interpretation": {
            "htf_context_summary": "السعر داخل قمة مخترقة يومية تم تأكيد اختراقها والابتعاد عنها ثم العودة للاختبار",
            "zone_quality_assessment": "منطقة مشتري صالحة ولم تُكسر بإغلاق",
            "pattern_context_assessment": "اكتمل نموذج الفيكي باترن على فاصل ربع ساعة بإغلاق أعلى شمعة الأم" if pattern_met else "لا يوجد نموذج فيكي مكتمل",
            "golden_rule_basis": "negation_of_negative",
        },
        "mandatory_rule_evaluation": [
            {"rule_id": "zone.broken_high", "status": "MET", "evidence_ids": ["BZ-1"], "basis": "قمة مخترقة مختبرة"},
            {"rule_id": "pattern.fakey", "status": "MET" if pattern_met else "NOT_MET", "evidence_ids": ["PAT-FAKEY-1"] if pattern_met else ["MKT-OBS"], "basis": "نموذج فيكي مكتمل" if pattern_met else "غير مكتمل"},
            {"rule_id": "method.stop", "status": "MET", "evidence_ids": ["PAT-FAKEY-1"] if pattern_met else ["MKT-OBS"], "basis": "الوقف تحت قاع النموذج أقل من ٣٪"},
        ],
        "opposing_evidence": [],
        "disqualifying_conditions": [],
        "contradiction_check": {"has_contradiction": contradiction, "notes": "لا يوجد تعارض" if not contradiction else "تعارض"},
        "decision": decision,
        "supporting_evidence_ids": extra_ev if extra_ev is not None else (["BZ-1", "PAT-FAKEY-1"] if pattern_met else ["BZ-1", "MKT-OBS"]),
        "supporting_rule_ids": extra_rules if extra_rules is not None else ["zone.broken_high", "pattern.fakey", "method.stop", "method.entry"],
        "proposed_levels": proposed_levels if proposed_levels is not None else {"entry": 102.5, "stop": 101.1, "target": 105.3},
        "explanation_ar": explanation_ar or "اكتمل الفيكي باترن داخل القمة المخترقة مع انتفاء السلبية ووقف أقل من ثلاثة بالمئة.",
    }


class TestAIDecisionProviderOffline(unittest.TestCase):
    def test_network_disabled_and_zero_budget_enforced(self):
        mkt, cutoff = _build_synthetic_fakey_market("SYN_AUTH")
        frames = mkt.causal_frames(cutoff)
        obs = evaluate_v1_setup("SYN_AUTH", frames, cutoff, ltf_frame=15)
        provider = AIDecisionProvider()
        with self.assertRaises(InferenceAuthorizationError):
            provider.decide_with_frames(obs, frames)

    def test_blinded_payload_contains_no_verdicts_or_labels(self):
        mkt, cutoff = _build_synthetic_fakey_market("SYN_BLIND")
        frames = mkt.causal_frames(cutoff)
        payload = build_blinded_ai_payload("SYN_BLIND", frames, cutoff, ltf_frame=15)
        prompt = build_ai_prompt(payload)
        self.assertIn("buyer_zones", payload)
        self.assertIn("completed_pattern", payload)
        self.assertIn("methodology_knowledge", payload)
        for forbidden in ("eligible", "disqualifiers", "QUALIFIED", "ground_truth_label"):
            self.assertNotIn(forbidden, prompt)

    def test_request_ceiling_enforced(self):
        mkt, cutoff = _build_synthetic_fakey_market("SYN_CAP")
        frames = mkt.causal_frames(cutoff)
        obs = evaluate_v1_setup("SYN_CAP", frames, cutoff, ltf_frame=15)
        key = f"SYN_CAP:{cutoff}"
        transport = OfflineReplayTransport({key: _envelope(_valid_ai_payload("NO_TRADE"))})
        provider = AIDecisionProvider(perception=False, legacy_perception_ack="legacy single-vocabulary fixtures: frozen V1 comparator path", transport=transport, max_requests=1)
        provider.decide_with_frames(obs, frames, case_key=key)
        with self.assertRaises(InferenceAuthorizationError):
            provider.decide_with_frames(obs, frames, case_key=key)

    def test_ai_can_independently_reject_qualified_setup(self):
        mkt, cutoff = _build_synthetic_fakey_market("SYN_REJ")
        frames = mkt.causal_frames(cutoff)
        obs = evaluate_v1_setup("SYN_REJ", frames, cutoff, ltf_frame=15)
        self.assertTrue(obs.eligible)

        key = f"SYN_REJ:{cutoff}"
        ai_no = _valid_ai_payload(
            "NO_TRADE",
            explanation_ar="رفضت الفرصة لأن منطقة المشتري واسعة نسبياً ونفضل الانتظار.",
        )
        provider = AIDecisionProvider(perception=False, legacy_perception_ack="legacy single-vocabulary fixtures: frozen V1 comparator path", transport=OfflineReplayTransport({key: _envelope(ai_no)}))
        dec = provider.decide_with_frames(obs, frames, case_key=key)
        self.assertEqual(dec.decision, "NO_TRADE")
        self.assertTrue(dec.ai_verified)
        self.assertFalse(dec.parsed_model_response.gate_overrode_ai)

    def test_deterministic_gate_blocks_unsafe_or_hallucinated_ai_enter(self):
        # 1) Trap setup (>3% stop) where AI wrongly says ENTER -> overridden to NO_TRADE, raw preserved
        mkt_wide, cutoff_wide = _build_synthetic_fakey_market("SYN_TRAP", stop_wide_pct=4.5)
        frames_w = mkt_wide.causal_frames(cutoff_wide)
        obs_w = evaluate_v1_setup("SYN_TRAP", frames_w, cutoff_wide, ltf_frame=15)
        self.assertFalse(obs_w.eligible)
        key_w = f"SYN_TRAP:{cutoff_wide}"
        p_w = AIDecisionProvider(perception=False, legacy_perception_ack="legacy single-vocabulary fixtures: frozen V1 comparator path", transport=OfflineReplayTransport({key_w: _envelope(_valid_ai_payload("ENTER"))}))
        dec_w = p_w.decide_with_frames(obs_w, frames_w, case_key=key_w)
        self.assertEqual(dec_w.decision, "NO_TRADE")
        self.assertEqual(dec_w.parsed_model_response.raw_decision, "ENTER")
        self.assertTrue(dec_w.parsed_model_response.gate_overrode_ai)

        # 2) Valid setup where AI hallucinates a non-existent rule_id or evidence_id -> blocked
        mkt_ok, cutoff_ok = _build_synthetic_fakey_market("SYN_BAD_CITE")
        frames_ok = mkt_ok.causal_frames(cutoff_ok)
        obs_ok = evaluate_v1_setup("SYN_BAD_CITE", frames_ok, cutoff_ok, ltf_frame=15)
        key_ok = f"SYN_BAD_CITE:{cutoff_ok}"
        bad_cite = _valid_ai_payload("ENTER", extra_rules=["pattern.invented_rule"], extra_ev=["EV-FAKE"])
        p_bad = AIDecisionProvider(perception=False, legacy_perception_ack="legacy single-vocabulary fixtures: frozen V1 comparator path", transport=OfflineReplayTransport({key_ok: _envelope(bad_cite)}))
        dec_bad = p_bad.decide_with_frames(obs_ok, frames_ok, case_key=key_ok)
        self.assertEqual(dec_bad.decision, "NO_TRADE")
        self.assertTrue(dec_bad.parsed_model_response.gate_overrode_ai)

        # 3) Valid setup where AI marks active contradiction yet says ENTER -> blocked
        contra = _valid_ai_payload("ENTER", contradiction=True)
        p_con = AIDecisionProvider(perception=False, legacy_perception_ack="legacy single-vocabulary fixtures: frozen V1 comparator path", transport=OfflineReplayTransport({key_ok: _envelope(contra)}))
        dec_con = p_con.decide_with_frames(obs_ok, frames_ok, case_key=key_ok)
        self.assertEqual(dec_con.decision, "NO_TRADE")
        self.assertTrue(dec_con.parsed_model_response.gate_overrode_ai)

        # 4) Insufficient HTF evidence where AI wrongly says ENTER -> overridden to ABSTAIN
        d0 = date(2026, 6, 1)
        bars_s = _full_15m_session(d0)
        mkt_s = CausalSymbolData("SYN_ABS", bars_s, bars_s, [_daily_bar(d0, 100, 101, 99, 100)], ltf_frame=15)
        cut_s = mkt_s.ltf_bars[-1]["end"]
        obs_s = evaluate_v1_setup("SYN_ABS", mkt_s.causal_frames(cut_s), cut_s, ltf_frame=15)
        key_s = f"SYN_ABS:{cut_s}"
        p_s = AIDecisionProvider(perception=False, legacy_perception_ack="legacy single-vocabulary fixtures: frozen V1 comparator path", transport=OfflineReplayTransport({key_s: _envelope(_valid_ai_payload("ENTER", extra_ev=["MKT-OBS"]))}))
        dec_s = p_s.decide_with_frames(obs_s, mkt_s.causal_frames(cut_s), case_key=key_s)
        self.assertEqual(dec_s.decision, "ABSTAIN")
        self.assertTrue(dec_s.parsed_model_response.gate_overrode_ai)

    def test_ai_decision_provider_end_to_end_in_paper_trader(self):
        mkt, cutoff = _build_synthetic_fakey_market("SYN_AI_E2E", exit_mode="target")
        key = f"SYN_AI_E2E:{cutoff}"

        class _SelectiveReplayTransport:
            def complete(self, req):
                if req["case_key"] == key:
                    return _envelope(_valid_ai_payload("ENTER"))
                has_pat = '"completed_pattern": null' not in req["messages"][0]["content"]
                return _envelope(
                    _valid_ai_payload(
                        "NO_TRADE",
                        pattern_met=has_pat,
                        explanation_ar="لا توجد فرصة مكتملة حالياً، ننتظر.",
                    )
                )

        provider = AIDecisionProvider(perception=False, legacy_perception_ack="legacy single-vocabulary fixtures: frozen V1 comparator path", transport=_SelectiveReplayTransport(), max_requests=600)
        with tempfile.TemporaryDirectory() as td:
            res = run_v1_paper_session(
                {"SYN_AI_E2E": mkt},
                ltf_frame=15,
                starting_cash_usd=1000.0,
                out_dir=Path(td),
                decision_provider=provider,
            )
            self.assertEqual(res["decision_source"], "ai_decision_provider")
            self.assertEqual(res["closed_trades_count"], 1)
            self.assertEqual(res["closed_trades"][0]["reason"], "target")
            self.assertTrue(res["ptdp_chain_ok"])
            self.assertTrue(res["journal_chain_ok"])

    def test_payload_removes_touched_hint_and_exposes_both_stop_conventions(self):
        mkt, cutoff = _build_synthetic_fakey_market("SYN_NO_HINT")
        payload = build_blinded_ai_payload("SYN_NO_HINT", mkt.causal_frames(cutoff), cutoff, ltf_frame=15)
        self.assertTrue(payload["buyer_zones"])
        for bz in payload["buyer_zones"]:
            self.assertNotIn("touched_by_recent_ltf", bz)
        self.assertIsNotNone(payload["recent_ltf_range"])
        pat = payload["completed_pattern"]
        self.assertIsNotNone(pat)
        self.assertIn("stop_distance_from_confirm_close_pct", pat)
        self.assertIn("stop_distance_from_mother_high_pct", pat)
        # confirm_close 102.5 > mother_high 102.4 -> confirm denominator % slightly higher
        self.assertGreater(pat["stop_distance_from_confirm_close_pct"], pat["stop_distance_from_mother_high_pct"])

    def test_deepseek_parser_rejects_truncation_duplicate_keys_and_inkling_tokens(self):
        good_env = json.dumps({
            "id": "cmpl_1",
            "model": "deepseek-chat",
            "choices": [{"index": 0, "finish_reason": "stop", "message": {"role": "assistant", "content": json.dumps(_valid_ai_payload("NO_TRADE"))}}],
            "usage": {"prompt_tokens": 1000, "completion_tokens": 250, "total_tokens": 1250},
        })
        p_ok = parse_deepseek_response(good_env)
        self.assertEqual(p_ok.decision, "NO_TRADE")
        self.assertIsNone(p_ok.parse_error)

        trunc_env = json.dumps({
            "choices": [{"finish_reason": "length", "message": {"role": "assistant", "content": "{\"decision\": \"NO_TRADE\"}"}}],
        })
        p_trunc = parse_deepseek_response(trunc_env)
        self.assertEqual(p_trunc.decision, "PARSE_ERROR")
        self.assertIn("deepseek_incomplete_finish_reason:length", p_trunc.parse_error)

        inkling_env = json.dumps({
            "choices": [{"finish_reason": "stop", "message": {"role": "assistant", "content": "<|message_model|> {\"decision\": \"ENTER\"}"}}],
        })
        p_ink = parse_deepseek_response(inkling_env)
        self.assertEqual(p_ink.decision, "PARSE_ERROR")
        self.assertEqual(p_ink.parse_error, "unexpected_inkling_g1_tokens_in_deepseek_response")

        dup_env = json.dumps({
            "choices": [{"finish_reason": "stop", "message": {"role": "assistant", "content": '{"decision": "NO_TRADE", "decision": "ENTER"}'}}],
        })
        p_dup = parse_deepseek_response(dup_env)
        self.assertEqual(p_dup.decision, "PARSE_ERROR")
        self.assertIn("content_json_error", p_dup.parse_error)

    def test_entailment_blocks_hallucinated_prices_untouched_zone_and_false_met(self):
        mkt, cutoff = _build_synthetic_fakey_market("SYN_ENT")
        frames = mkt.causal_frames(cutoff)
        obs = evaluate_v1_setup("SYN_ENT", frames, cutoff, ltf_frame=15)
        blinded = build_blinded_ai_payload("SYN_ENT", frames, cutoff, ltf_frame=15)

        # 1) Hallucinated price (>0.5% away from confirm_close=102.5)
        bad_px = _valid_ai_payload("ENTER", proposed_levels={"entry": 110.0, "stop": 108.5, "target": 113.0})
        ent_px = validate_ai_entailment(bad_px, blinded)
        self.assertEqual(ent_px["overall"], "fail")
        self.assertIn("levels", ent_px["failed_gates"])

        # 2) Citing an untouched buyer zone -> overclaim on zone
        untouched_blinded = json.loads(json.dumps(blinded))
        for z in untouched_blinded["buyer_zones"]:
            z["lo"] = 50.0
            z["hi"] = 51.0
            z["htf_retested"] = False
        ent_zone = validate_ai_entailment(_valid_ai_payload("ENTER"), untouched_blinded)
        self.assertEqual(ent_zone["overall"], "fail")
        self.assertEqual(ent_zone["gates"]["zone"]["verdict"], "overclaim")

        # 3) Claiming pattern.fakey MET when completed_pattern is None
        no_pat_blinded = json.loads(json.dumps(blinded))
        no_pat_blinded["completed_pattern"] = None
        ent_pat = validate_ai_entailment(_valid_ai_payload("NO_TRADE", pattern_met=True), no_pat_blinded)
        self.assertEqual(ent_pat["overall"], "fail")
        self.assertEqual(ent_pat["gates"]["pattern"]["verdict"], "contradicts")

        # 4) Provider gates bad-price ENTER down to NO_TRADE while preserving raw_decision
        key = f"SYN_ENT:{cutoff}"
        provider = AIDecisionProvider(perception=False, legacy_perception_ack="legacy single-vocabulary fixtures: frozen V1 comparator path", transport=OfflineReplayTransport({key: _envelope(bad_px)}))
        res = provider.decide_with_frames(obs, frames, case_key=key)
        self.assertEqual(res.decision, "NO_TRADE")
        self.assertEqual(res.parsed_model_response.raw_decision, "ENTER")
        self.assertTrue(res.parsed_model_response.gate_overrode_ai)

    def test_budget_reservation_ledger_single_use_and_pre_call_reservation(self):
        mkt, cutoff = _build_synthetic_fakey_market("SYN_LEDGER")
        frames = mkt.causal_frames(cutoff)
        obs = evaluate_v1_setup("SYN_LEDGER", frames, cutoff, ltf_frame=15)
        key = f"SYN_LEDGER:{cutoff}"

        env_with_usage = json.dumps({
            "choices": [{"finish_reason": "stop", "message": {"content": json.dumps(_valid_ai_payload("NO_TRADE"))}}],
            "usage": {"prompt_tokens": 2000, "completion_tokens": 300, "total_tokens": 2300},
        })
        with tempfile.TemporaryDirectory() as td:
            ledger_path = Path(td) / "budget_ledger.json"
            ledger = BudgetReservationLedger(ledger_path)
            provider = AIDecisionProvider(
                perception=False, legacy_perception_ack="legacy single-vocabulary fixtures: frozen V1 comparator path",
                transport=OfflineReplayTransport({key: env_with_usage}),
                max_budget_usd=0.05,
                max_requests=5,
                ledger=ledger,
                authorization_id="auth_once_001",
                phase="preflight",
            )
            provider.decide_with_frames(obs, frames, case_key=key)
            self.assertEqual(ledger.state["phase_counts"]["preflight"], 1)
            self.assertGreater(ledger.state["committed_usd"], 0.0)
            self.assertEqual(ledger.state["requests_reserved"], 0)
            ledger.close_authorization()

            # Replay with same authorization_id MUST raise InferenceAuthorizationError
            ledger_reloaded = BudgetReservationLedger(ledger_path)
            provider_replay = AIDecisionProvider(
                perception=False, legacy_perception_ack="legacy single-vocabulary fixtures: frozen V1 comparator path",
                transport=OfflineReplayTransport({key: env_with_usage}),
                max_budget_usd=0.05,
                max_requests=5,
                ledger=ledger_reloaded,
                authorization_id="auth_once_001",
                phase="scored_exam",
            )
            with self.assertRaises(InferenceAuthorizationError):
                provider_replay.decide_with_frames(obs, frames, case_key=key)

            # Tiny budget ceiling blocks call BEFORE calling transport
            tight_ledger = BudgetReservationLedger(Path(td) / "tight.json")
            tight_provider = AIDecisionProvider(
                perception=False, legacy_perception_ack="legacy single-vocabulary fixtures: frozen V1 comparator path",
                transport=OfflineReplayTransport({key: env_with_usage}),
                max_budget_usd=0.0001,
                max_requests=5,
                ledger=tight_ledger,
                authorization_id="auth_tight_001",
            )
            with self.assertRaises(InferenceAuthorizationError):
                tight_provider.decide_with_frames(obs, frames, case_key=key)

    def test_qualification_scorer_10_scorecards_3x3_and_degenerate_rejector_fails(self):
        # 1) Good balanced exam: 15 ENTER, 10 NO_TRADE, 5 ABSTAIN
        good_records = (
            [{"teacher_verdict": "ENTER", "raw_decision": "ENTER", "gated_decision": "ENTER", "valid_schema": True, "entailment_overall": "pass"} for _ in range(15)]
            + [{"teacher_verdict": "NO_TRADE", "raw_decision": "NO_TRADE", "gated_decision": "NO_TRADE", "valid_schema": True, "entailment_overall": "pass"} for _ in range(10)]
            + [{"teacher_verdict": "ABSTAIN", "raw_decision": "ABSTAIN", "gated_decision": "ABSTAIN", "valid_schema": True, "entailment_overall": "pass"} for _ in range(5)]
        )
        res_good = score_qualification_run(good_records)
        self.assertTrue(res_good["qualified"])
        self.assertEqual(len(res_good["scorecards"]), 10)
        self.assertEqual(res_good["raw_confusion_matrix"]["matrix"]["ENTER"]["ENTER"], 15)

        # 2) Degenerate all-NO_TRADE rejector MUST FAIL even with 0 FP!
        reject_all_records = [
            {
                "teacher_verdict": r["teacher_verdict"],
                "raw_decision": "NO_TRADE" if r["teacher_verdict"] != "ABSTAIN" else "ABSTAIN",
                "gated_decision": "NO_TRADE" if r["teacher_verdict"] != "ABSTAIN" else "ABSTAIN",
                "valid_schema": True,
                "entailment_overall": "pass",
            }
            for r in good_records
        ]
        res_deg = score_qualification_run(reject_all_records)
        self.assertFalse(res_deg["qualified"])
        self.assertIn("5_enter_recall_on_positives", res_deg["failed_scorecards"])
        self.assertIn("10_anti_degenerate_rejector", res_deg["failed_scorecards"])

        # 3) Existing offline semantic suite & B001 registry integrity check ($0.00 spend)
        sem_audit = evaluate_offline_semantic_suite()
        self.assertEqual(sem_audit["semantic_test_cases_total"], 25)
        self.assertTrue(sem_audit["semantic_registry_integrity_ok"])
        self.assertEqual(sem_audit["b001_reference_labels_total"], 20)

        # 4) Even 1 unsupported ENTER or contradiction in RAW output MUST FAIL (threshold 1.0),
        # even if the deterministic gate caught it (unsupported_enter_survived_gate == False).
        one_contradiction = [dict(r) for r in good_records]
        one_contradiction[0]["entailment_overall"] = "fail"
        one_contradiction[0]["gated_decision"] = "NO_TRADE"
        res_contra = score_qualification_run(one_contradiction)
        self.assertFalse(res_contra["qualified"])
        self.assertIn("3_entailment_pass_rate", res_contra["failed_scorecards"])
        # Raw vs gated matrices stay separate
        self.assertEqual(res_contra["raw_confusion_matrix"]["matrix"]["ENTER"]["ENTER"], 15)
        self.assertEqual(res_contra["gated_confusion_matrix"]["matrix"]["ENTER"]["ENTER"], 14)
        self.assertEqual(res_contra["gated_confusion_matrix"]["matrix"]["ENTER"]["NO_TRADE"], 1)

    def test_budget_ledger_concurrent_retries_and_interruption_safety(self):
        mkt, cutoff = _build_synthetic_fakey_market("SYN_CONC")
        frames = mkt.causal_frames(cutoff)
        obs = evaluate_v1_setup("SYN_CONC", frames, cutoff, ltf_frame=15)
        # Task 2 stop convention check: entry stop % (confirm_close) >= teacher pattern_stop_pct (mother_high)
        self.assertIsNotNone(obs.pattern_stop_pct)
        self.assertGreaterEqual(obs.stop_pct, obs.pattern_stop_pct)

        key = f"SYN_CONC:{cutoff}"
        env_with_usage = json.dumps({
            "choices": [{"finish_reason": "stop", "message": {"content": json.dumps(_valid_ai_payload("NO_TRADE"))}}],
            "usage": {"prompt_tokens": 2000, "completion_tokens": 300, "total_tokens": 2300},
        })
        with tempfile.TemporaryDirectory() as td:
            # 1) Retry phase cap is enforced independently so retries cannot steal exam budget
            cap_ledger = BudgetReservationLedger(
                Path(td) / "phase_caps.json",
                phase_request_caps={"preflight": 1, "scored_exam": 3, "retry": 1},
            )
            p_retry = AIDecisionProvider(
                perception=False, legacy_perception_ack="legacy single-vocabulary fixtures: frozen V1 comparator path",
                transport=OfflineReplayTransport({key: env_with_usage}),
                max_budget_usd=1.0,
                max_requests=5,
                ledger=cap_ledger,
                authorization_id="auth_caps_001",
                phase="retry",
            )
            p_retry.decide_with_frames(obs, frames, case_key=key)  # consumes 1/1 retry allowance
            with self.assertRaises(InferenceAuthorizationError):
                p_retry.decide_with_frames(obs, frames, case_key=key)  # 2nd retry blocked cleanly

            # 2) Interrupted execution (transport crash) settles worst_usd persistently on disk
            int_path = Path(td) / "interrupted.json"
            int_ledger = BudgetReservationLedger(int_path)

            class _CrashingTransport:
                def complete(self, req):
                    raise RuntimeError("simulated_network_drop")

            p_crash = AIDecisionProvider(
                perception=False, legacy_perception_ack="legacy single-vocabulary fixtures: frozen V1 comparator path",
                transport=_CrashingTransport(),
                max_budget_usd=0.05,
                max_requests=5,
                ledger=int_ledger,
                authorization_id="auth_int_001",
            )
            with self.assertRaises(RuntimeError):
                p_crash.decide_with_frames(obs, frames, case_key=key)
            reloaded = BudgetReservationLedger(int_path)
            self.assertEqual(reloaded.state["requests_committed"], 1)
            self.assertEqual(reloaded.state["requests_reserved"], 0)
            self.assertGreater(reloaded.state["committed_usd"], 0.0)

            # 3) Concurrent calls under ThreadPoolExecutor cannot bypass max_requests=2
            conc_path = Path(td) / "concurrent.json"
            conc_ledger = BudgetReservationLedger(conc_path)
            conc_provider = AIDecisionProvider(
                perception=False, legacy_perception_ack="legacy single-vocabulary fixtures: frozen V1 comparator path",
                transport=OfflineReplayTransport({key: env_with_usage}),
                max_budget_usd=1.0,
                max_requests=2,
                ledger=conc_ledger,
                authorization_id="auth_conc_001",
            )

            def _worker(_i: int) -> str:
                try:
                    conc_provider.decide_with_frames(obs, frames, case_key=key)
                    return "ok"
                except InferenceAuthorizationError:
                    return "blocked"

            with ThreadPoolExecutor(max_workers=6) as pool:
                outcomes = list(pool.map(_worker, range(6)))
            self.assertEqual(outcomes.count("ok"), 2)
            self.assertEqual(outcomes.count("blocked"), 4)
            final_conc = BudgetReservationLedger(conc_path)
            self.assertEqual(final_conc.state["requests_committed"], 2)

    def test_preflight_contract_input_bound_and_exam_preserves_primary_failures(self):
        mkt, cutoff = _build_synthetic_fakey_market("SYN_EXAM")
        frames = mkt.causal_frames(cutoff)
        obs = evaluate_v1_setup("SYN_EXAM", frames, cutoff, ltf_frame=15)
        self.assertTrue(obs.eligible)

        # 1) Input token bound is genuinely enforced BEFORE calling transport
        tiny_cap_provider = AIDecisionProvider(
                perception=False, legacy_perception_ack="legacy single-vocabulary fixtures: frozen V1 comparator path",
            transport=OfflineReplayTransport({}),
            max_budget_usd=0.10,
            max_requests=5,
            max_input_tokens=50,
        )
        with self.assertRaises(InferenceAuthorizationError):
            tiny_cap_provider.decide_with_frames(obs, frames, case_key="SYN_TINY")

        # 2) validate_preflight_contract catches malformed / truncated / non-deepseek contract
        bad_pf = json.dumps({"model": "deepseek-flash", "choices": [{"finish_reason": "length", "message": {"content": "{\"ok\": true}"}}], "usage": {"prompt_tokens": 10, "completion_tokens": 5}})
        self.assertFalse(validate_preflight_contract(bad_pf)["ok"])

        good_pf = json.dumps({
            "model": "deepseek-flash",
            "choices": [{"finish_reason": "stop", "message": {"content": '{"ok": true}'}}],
            "usage": {"prompt_tokens": 12, "completion_tokens": 6},
        })
        self.assertTrue(validate_preflight_contract(good_pf)["ok"])

        # 3) run_scored_examination preserves failed primary answer even when retry succeeds
        class _ExamReplay:
            def __init__(self) -> None:
                self.calls = []

            def complete(self, req):
                self.calls.append((req["case_key"], req.get("phase")))
                if req["case_key"] == "PREFLIGHT":
                    return good_pf
                if req["case_key"] == "CASE_MALFORMED" and req.get("phase") == "scored_exam":
                    return json.dumps({
                        "model": "deepseek-flash",
                        "choices": [{"finish_reason": "stop", "message": {"content": "NOT_JSON"}}],
                        "usage": {"prompt_tokens": 1000, "completion_tokens": 10},
                    })
                return json.dumps({
                    "model": "deepseek-flash",
                    "choices": [{"finish_reason": "stop", "message": {"content": json.dumps(_valid_ai_payload("ENTER"), ensure_ascii=False)}}],
                    "usage": {"prompt_tokens": 1200, "completion_tokens": 200},
                })

        with tempfile.TemporaryDirectory() as td:
            ledger = BudgetReservationLedger(
                Path(td) / "exam_ledger.json",
                phase_request_caps={"preflight": 1, "scored_exam": 2, "retry": 2},
            )
            provider = AIDecisionProvider(
                perception=False, legacy_perception_ack="legacy single-vocabulary fixtures: frozen V1 comparator path",
                transport=_ExamReplay(),
                allow_network=True,
                max_budget_usd=0.1596,
                max_requests=5,
                ledger=ledger,
                authorization_id="auth_exam_001",
            )
            exam_report = run_scored_examination(
                cases=[
                    {"case_id": "CASE_OK", "obs": obs, "frames": frames, "deterministic_decision": "ENTER"},
                    {"case_id": "CASE_MALFORMED", "obs": obs, "frames": frames, "deterministic_decision": "ENTER"},
                ],
                provider=provider,
                allow_retries=True,
            )
            self.assertEqual(exam_report["certification_status"], "INITIAL_DEVELOPMENT_EXAM_NOT_FINAL_CERTIFICATION")
            # Primary result for CASE_MALFORMED stays PARSE_ERROR (retry did NOT overwrite!)
            by_cid = {r["case_id"]: r for r in exam_report["primary_results"]}
            self.assertEqual(by_cid["CASE_MALFORMED"]["raw_decision"], "PARSE_ERROR")
            self.assertEqual(exam_report["error_telemetry"]["malformed_responses_count"], 1)
            self.assertEqual(len(exam_report["retry_diagnostics"]), 1)
            self.assertEqual(exam_report["retry_diagnostics"][0]["retry_raw_decision"], "ENTER")
            self.assertEqual(exam_report["ledger_phase_counts"], {"preflight": 1, "scored_exam": 2, "retry": 1})
            self.assertEqual(exam_report["vs_independent_teacher_labels"]["n_independent"], 0)


if __name__ == "__main__":
    unittest.main()
