"""Offline unit & integration tests for core/ai_decision_provider.py ($0.00 spend)."""
from __future__ import annotations

import json
import sys
import tempfile
import unittest
from datetime import date
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
for p in (str(REPO_ROOT), str(REPO_ROOT / "runtime"), str(REPO_ROOT / "practice"), str(REPO_ROOT / "scripts")):
    if p not in sys.path:
        sys.path.insert(0, p)

from core.ai_decision_provider import (  # noqa: E402
    AIDecisionProvider,
    InferenceAuthorizationError,
    OfflineReplayTransport,
    build_ai_prompt,
    build_blinded_ai_payload,
)
from core.deterministic_engine import evaluate_v1_setup  # noqa: E402
from core.test_v1_integration import _build_synthetic_fakey_market, _daily_bar, _full_15m_session  # noqa: E402
from v1_paper_trader import CausalSymbolData, run_v1_paper_session  # noqa: E402


def _envelope(payload_obj: dict) -> str:
    return json.dumps({"choices": [{"message": {"content": json.dumps(payload_obj, ensure_ascii=False)}}]}, ensure_ascii=False)


def _valid_ai_payload(decision: str = "ENTER", *, contradiction: bool = False, extra_rules=None, extra_ev=None, explanation_ar=None) -> dict:
    return {
        "verified_observations": {
            "htf_structure": "مسار صاعد على اليومي مع قمة مخترقة",
            "buyer_zone_id": "BZ-1",
            "seller_zone_id": None,
            "pattern_id": "PAT-FAKEY-1",
            "volume_assessment": "ترتيب كميات عادي",
        },
        "methodological_interpretation": {
            "htf_context_summary": "السعر داخل قمة مخترقة يومية تم تأكيد اختراقها والابتعاد عنها ثم العودة للاختبار",
            "zone_quality_assessment": "منطقة مشتري صالحة ولم تُكسر بإغلاق",
            "pattern_context_assessment": "اكتمل نموذج الفيكي باترن على فاصل ربع ساعة بإغلاق أعلى شمعة الأم",
            "golden_rule_basis": "negation_of_negative",
        },
        "mandatory_rule_evaluation": [
            {"rule_id": "zone.broken_high", "status": "MET", "evidence_ids": ["BZ-1"], "basis": "قمة مخترقة مختبرة"},
            {"rule_id": "pattern.fakey", "status": "MET", "evidence_ids": ["PAT-FAKEY-1"], "basis": "نموذج فيكي مكتمل"},
            {"rule_id": "method.stop", "status": "MET", "evidence_ids": ["PAT-FAKEY-1"], "basis": "الوقف تحت قاع النموذج أقل من ٣٪"},
        ],
        "disqualifying_conditions": [],
        "contradiction_check": {"has_contradiction": contradiction, "notes": "لا يوجد تعارض" if not contradiction else "تعارض"},
        "decision": decision,
        "supporting_evidence_ids": extra_ev if extra_ev is not None else ["BZ-1", "PAT-FAKEY-1"],
        "supporting_rule_ids": extra_rules if extra_rules is not None else ["zone.broken_high", "pattern.fakey", "method.stop", "method.entry"],
        "proposed_levels": {"entry": 102.5, "stop": 101.1, "target": 105.3},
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
        provider = AIDecisionProvider(transport=transport, max_requests=1)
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
        provider = AIDecisionProvider(transport=OfflineReplayTransport({key: _envelope(ai_no)}))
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
        p_w = AIDecisionProvider(transport=OfflineReplayTransport({key_w: _envelope(_valid_ai_payload("ENTER"))}))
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
        p_bad = AIDecisionProvider(transport=OfflineReplayTransport({key_ok: _envelope(bad_cite)}))
        dec_bad = p_bad.decide_with_frames(obs_ok, frames_ok, case_key=key_ok)
        self.assertEqual(dec_bad.decision, "NO_TRADE")
        self.assertTrue(dec_bad.parsed_model_response.gate_overrode_ai)

        # 3) Valid setup where AI marks active contradiction yet says ENTER -> blocked
        contra = _valid_ai_payload("ENTER", contradiction=True)
        p_con = AIDecisionProvider(transport=OfflineReplayTransport({key_ok: _envelope(contra)}))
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
        p_s = AIDecisionProvider(transport=OfflineReplayTransport({key_s: _envelope(_valid_ai_payload("ENTER", extra_ev=["MKT-OBS"]))}))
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
                return _envelope(_valid_ai_payload("NO_TRADE", explanation_ar="لا توجد فرصة مكتملة حالياً، ننتظر."))

        provider = AIDecisionProvider(transport=_SelectiveReplayTransport(), max_requests=600)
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


if __name__ == "__main__":
    unittest.main()
