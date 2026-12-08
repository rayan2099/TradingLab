"""Structural trend fact (D-116) and symmetric trend entailment: offline tests, no inference."""
from __future__ import annotations

import json
import sys
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
if str(REPO) not in sys.path:
    sys.path.insert(0, str(REPO))

from core.structural_trend import (  # noqa: E402
    STATES, build_host_structural_facts, classify_structure, downtrend_fact, uptrend_fact,
)

H = 3_600_000


def bars(hl, start=0, step=H):
    """Bars from (high, low) pairs; close at the midpoint unless a 3-tuple gives it."""
    out = []
    for i, x in enumerate(hl):
        h, l = x[0], x[1]
        c = x[2] if len(x) > 2 else (h + l) / 2
        t = start + i * step
        out.append({"t": t, "end": t + step, "o": c, "h": h, "l": l, "c": c, "v": 1.0, "et_date": f"d{i}"})
    return out


def end(b):
    return b[-1]["end"]


def stub_facts(daily="ESTABLISHED_UP", h1="ESTABLISHED_UP"):
    """Validator-mechanics stub: explicit structural states, no bars (tests only)."""
    return {"definition": "test_stub", "frames": {"daily": {"state": daily}, "60m": {"state": h1}}}


# swing sequences: each zig-zag point is a pivot with k = 1
UP = [(10, 9), (12, 10), (11, 9.5), (13, 10.5), (12, 10.2), (14, 11), (13.5, 11.5)]
UP_EST = UP + [(13, 11.2), (14.5, 12)]  # higher low confirmed after the higher high
DOWN = [(14, 13), (13, 11), (13.5, 12), (12, 10), (12.5, 11), (11, 9), (11.5, 9.5)]


class ClassifierTests(unittest.TestCase):
    def test_established_uptrend(self):
        b = bars(UP_EST)
        r = classify_structure(b, end(b))
        self.assertEqual(r["state"], "ESTABLISHED_UP", r)

    def test_established_downtrend(self):
        b = bars(DOWN)
        r = classify_structure(b, end(b))
        self.assertEqual(r["state"], "ESTABLISHED_DOWN", r)
        self.assertEqual([s["price"] for s in r["swing_highs"]], [13.5, 12.5])

    def test_declining_candles_alone_are_not_a_downtrend(self):
        # every candle lower than the last: no confirmed swing at all
        b = bars([(20 - i, 19 - i) for i in range(12)])
        r = classify_structure(b, end(b))
        self.assertEqual(r["state"], "INSUFFICIENT")
        self.assertNotIn("down", r["state"].lower())

    def test_corrective_leg_after_confirmed_higher_high(self):
        # HL at 10.5 then HH at 14, then a smooth decline with no new swing
        b = bars([(10, 9), (12, 10), (11, 9.5), (13, 10.5), (12, 10.2), (14, 12), (13.5, 11.8), (13.2, 11.6), (12.9, 11.4)])
        r = classify_structure(b, end(b))
        self.assertEqual(r["state"], "CORRECTIVE_IN_UPTREND", r)

    def test_corrective_label_needs_established_upward_structure(self):
        # one higher high only (single swing low): a decline is INSUFFICIENT, not corrective
        b = bars([(10, 9), (12, 10), (11, 9.5), (13, 10.5), (12.6, 10.6), (12.2, 10.4)])
        self.assertEqual(classify_structure(b, end(b))["state"], "INSUFFICIENT")

    def test_insufficient_swings_have_no_directional_fallback(self):
        rising = bars([(10 + i, 9 + i) for i in range(10)])
        self.assertEqual(classify_structure(rising, end(rising))["state"], "INSUFFICIENT")
        self.assertEqual(classify_structure(rising[:2], end(rising))["state"], "INSUFFICIENT")

    def test_conflicting_structure_is_undetermined(self):
        # higher high with lower low (expanding), and lower high with higher low (contracting)
        expanding = bars([(10, 9), (12, 9.5), (11, 8.5), (13, 9), (12, 8), (12.5, 8.4)])
        contracting = bars([(10, 9), (14, 10), (12, 9.6), (13, 11), (12, 10), (12.5, 10.5)])
        self.assertEqual(classify_structure(expanding, end(expanding))["state"], "UNDETERMINED")
        self.assertEqual(classify_structure(contracting, end(contracting))["state"], "UNDETERMINED")

    def test_up_structure_broken_on_close_is_undetermined(self):
        b = bars(UP_EST + [(12, 10.5, 10.9)])  # closes below the last confirmed swing low (11.2)
        self.assertEqual(classify_structure(b, end(b))["state"], "UNDETERMINED")

    def test_wick_below_last_swing_low_with_close_above_keeps_structure(self):
        b = bars(UP_EST + [(13, 11.0, 12.0)])
        self.assertIn(classify_structure(b, end(b))["state"], ("ESTABLISHED_UP", "CORRECTIVE_IN_UPTREND"))

    def test_session_gap_pivot_follows_the_locked_rule(self):
        # a gap up after a decline makes the pre-gap bar a confirmed k=1 low (locked rule, no gap filter)
        day1 = [(10, 9), (12, 10), (11, 9.5), (13, 10.5), (12.5, 10.2), (12.0, 10.0)]
        b = bars(day1)
        gap_open = bars([(12.6, 11.4), (12.8, 11.6)], start=end(b) + 17 * H)
        b2 = b + gap_open
        r = classify_structure(b2, end(b2))
        self.assertIn(10.0, [s["price"] for s in r["swing_lows"]])
        self.assertEqual(r["state"], "CORRECTIVE_IN_UPTREND" if r["swing_highs"][-1]["t"] > r["swing_lows"][-1]["t"] else r["state"])

    def test_causal_confirmation_waits_for_the_next_closed_bar(self):
        b = bars(UP)
        # cutoff before the last bar closes: the 14/11 swing high is not yet confirmed
        early = classify_structure(b, b[-1]["end"] - 1)
        late = classify_structure(b, b[-1]["end"])
        self.assertNotIn(14, [s["price"] for s in early["swing_highs"]])
        self.assertIn(14, [s["price"] for s in late["swing_highs"]])
        for s in late["swing_highs"] + late["swing_lows"]:
            self.assertLessEqual(s["known_at"], b[-1]["end"])

    def test_bars_after_cutoff_are_ignored(self):
        b = bars(UP)
        future = bars([(5, 1), (6, 2)], start=end(b))
        self.assertEqual(classify_structure(b + future, end(b)), classify_structure(b, end(b)))

    def test_states_are_closed_set(self):
        for seq in (UP, DOWN, UP[:3]):
            b = bars(seq)
            self.assertIn(classify_structure(b, end(b))["state"], STATES)


class FactTests(unittest.TestCase):
    def test_downtrend_fact(self):
        self.assertEqual(downtrend_fact(stub_facts("ESTABLISHED_DOWN", "ESTABLISHED_UP")), "present")
        self.assertEqual(downtrend_fact(stub_facts("ESTABLISHED_UP", "CORRECTIVE_IN_UPTREND")), "clear")
        for s in ("INSUFFICIENT", "UNDETERMINED"):
            self.assertEqual(downtrend_fact(stub_facts("ESTABLISHED_UP", s)), "unknown")
        self.assertEqual(downtrend_fact(stub_facts("INSUFFICIENT", "ESTABLISHED_UP"), "60m"), "clear")
        self.assertEqual(downtrend_fact({}), "unknown")

    def test_absence_of_downtrend_does_not_establish_uptrend(self):
        self.assertEqual(uptrend_fact(stub_facts("INSUFFICIENT", "INSUFFICIENT")), "unknown")
        self.assertEqual(uptrend_fact(stub_facts("UNDETERMINED", "ESTABLISHED_DOWN")), "absent")
        self.assertEqual(uptrend_fact(stub_facts("INSUFFICIENT", "CORRECTIVE_IN_UPTREND")), "present")


def _dv2():
    scripts = str(REPO / "scripts")
    if scripts not in sys.path:
        sys.path.insert(0, scripts)
    import run_dev_validation_v2 as dv  # noqa: PLC0415
    return dv


class Dv2Dash1RegressionTests(unittest.TestCase):
    """Offline replay of the frozen DV2-1 claims (no model call; the frozen files are not touched)."""

    @classmethod
    def setUpClass(cls):
        from core.ai_decision_provider import build_blinded_ai_payload  # noqa: PLC0415
        import core.test_decision_turn_guard as tg  # noqa: PLC0415
        cls.dv = _dv2()
        cls.case = [c for c in cls.dv.build_cases() if c["case_id"] == "DV2-1"][0]
        cls.blinded = build_blinded_ai_payload("DV2-1", cls.case["frames"], cls.case["cutoff"], ltf_frame=15)
        cls.facts = cls.dv.host_facts_for(cls.case)
        cls.tg = tg

    def test_host_structure_at_cutoff(self):
        f = self.facts["frames"]
        self.assertEqual(f["60m"]["state"], "ESTABLISHED_UP")
        self.assertEqual([s["price"] for s in f["60m"]["swing_highs"]], [47.6345, 50.0785])
        self.assertEqual(f["daily"]["state"], "INSUFFICIENT")  # one confirmed daily swing low only
        self.assertEqual(downtrend_fact(self.facts), "unknown")
        self.assertEqual(downtrend_fact(self.facts, "60m"), "clear")

    def _frozen_like_no_trade(self):
        """Same claims as the frozen DV2-1 submission (60m downtrend PRESENT, BLOCKING, NO_TRADE)."""
        from core.test_rule_polarity import PolarityTests  # noqa: PLC0415
        holder = type("H", (), {"blinded": self.blinded})()
        obj = PolarityTests._good(holder)
        obj["decision"] = "NO_TRADE"
        obj["proposed_levels"] = {"entry": None, "stop": None, "target": None}
        for it in obj["mandatory_rule_evaluation"]:
            if it["rule_id"] == "zone.downtrend":
                it["status"] = "PRESENT"
        obj["mandatory_rule_evaluation"].append(
            {"rule_id": "zone.uptrend", "role": "OBSERVATION", "status": "NOT_OBSERVED", "evidence_ids": ["MKT-OBS"], "basis": "b"})
        obj["disqualifying_conditions"] = [{"code": "HTF_DOWNTREND_60M", "severity": "BLOCKING", "detail": "lower highs and lows"}]
        obj["opposing_evidence"] = [{"kind": "htf_downtrend", "evidence_ids": ["MKT-OBS"], "detail": "d"}]
        return obj

    def _validate(self, obj, facts):
        from core.ai_decision_provider import validate_and_gate_ai_response  # noqa: PLC0415
        from core.test_rule_polarity import _env  # noqa: PLC0415
        return validate_and_gate_ai_response(_env(obj), self.blinded, self.case["obs"], require_contract_v2=True, host_facts=facts)

    def test_unsupported_60m_downtrend_claim_fails_entailment_and_stays_no_trade(self):
        res, rep = self._validate(self._frozen_like_no_trade(), self.facts)
        self.assertEqual(rep.entailment_overall, "fail")
        self.assertIn("trend", rep.entailment_gates)
        self.assertEqual(rep.entailment_gates["trend"]["verdict"], "contradicts")  # 60m has confirmed upward structure
        self.assertIn("HTF_DOWNTREND_60M", rep.entailment_gates["trend"]["detail"])
        self.assertEqual(res.decision, "NO_TRADE")

    def test_frozen_submission_replay_if_present(self):
        snap = Path.home() / "TradingLab_Data/role_b_pilot/host_state/decision_turns/dev_v2/DV2-1.submission.16ba7073f90a2f24.json"
        if not snap.is_file():
            self.skipTest("frozen DV2-1 snapshot not on this machine")
        raw = snap.read_bytes()
        from core.ai_decision_provider import validate_and_gate_ai_response  # noqa: PLC0415
        env = json.dumps({"model": "role_b", "choices": [{"finish_reason": "stop", "message": {"content": raw.decode("utf-8")}}]})
        res, rep = validate_and_gate_ai_response(env, self.blinded, self.case["obs"], require_contract_v2=True, host_facts=self.facts)
        self.assertEqual(rep.raw_decision, "NO_TRADE")
        self.assertEqual(rep.entailment_gates["trend"]["verdict"], "contradicts")
        self.assertEqual(res.decision, "NO_TRADE")
        self.assertEqual(snap.read_bytes(), raw)  # read-only

    def test_old_enter_reference_answer_is_not_enter_under_d116(self):
        ans = self.tg._correct_answer(self.case, self.blinded)
        res, rep = self._validate(ans, self.facts)
        self.assertEqual(rep.raw_decision, "ENTER")
        self.assertNotEqual(res.decision, "ENTER")  # daily structure INSUFFICIENT -> ENTER not allowed
        self.assertEqual(rep.entailment_gates["trend"]["verdict"], "overclaim")

    def test_entailment_failure_never_upgrades(self):
        base = self._frozen_like_no_trade()
        for dec in ("NO_TRADE", "ABSTAIN"):
            for facts in (self.facts, stub_facts(), stub_facts("ESTABLISHED_DOWN"), stub_facts("INSUFFICIENT", "UNDETERMINED"), None):
                obj = dict(base, decision=dec)
                res, _ = self._validate(obj, facts)
                self.assertEqual(res.decision, dec, (dec, facts))

    def test_missing_host_facts_fail_closed(self):
        res, rep = self._validate(self.tg._correct_answer(self.case, self.blinded), None)
        self.assertEqual(rep.entailment_gates["trend"]["verdict"], "overclaim")
        self.assertNotEqual(res.decision, "ENTER")


class SymmetricTrendGateTests(unittest.TestCase):
    """PRESENT and ABSENT trend claims are both checked, on every decision."""

    @classmethod
    def setUpClass(cls):
        Dv2Dash1RegressionTests.setUpClass.__func__(cls)

    _frozen_like_no_trade = Dv2Dash1RegressionTests._frozen_like_no_trade
    _validate = Dv2Dash1RegressionTests._validate

    def _with_downtrend(self, status, dec):
        obj = self._frozen_like_no_trade()
        obj["decision"] = dec
        obj["disqualifying_conditions"], obj["opposing_evidence"] = [], []
        obj["mandatory_rule_evaluation"] = [i for i in obj["mandatory_rule_evaluation"] if i["rule_id"] != "zone.uptrend"]
        for it in obj["mandatory_rule_evaluation"]:
            if it["rule_id"] == "zone.downtrend":
                it["status"] = status
        return obj

    def test_matrix(self):
        want = {  # (claim, host fact) -> trend gate verdict
            ("PRESENT", "present"): "ok", ("PRESENT", "clear"): "contradicts", ("PRESENT", "unknown"): "overclaim",
            ("ABSENT", "present"): "contradicts", ("ABSENT", "clear"): "ok", ("ABSENT", "unknown"): "overclaim",
            ("INSUFFICIENT", "present"): "ok", ("INSUFFICIENT", "clear"): "ok", ("INSUFFICIENT", "unknown"): "ok",
        }
        facts = {"present": stub_facts("ESTABLISHED_DOWN"), "clear": stub_facts(), "unknown": stub_facts("INSUFFICIENT")}
        for (claim, fact), verdict in want.items():
            for dec in ("NO_TRADE", "ABSTAIN"):
                _, rep = self._validate(self._with_downtrend(claim, dec), facts[fact])
                self.assertEqual(rep.entailment_gates["trend"]["verdict"], verdict, (claim, fact, dec))

    def test_enter_needs_confirmed_absence(self):
        ans = self.tg._correct_answer(self.case, self.blinded)
        res, rep = self._validate(ans, stub_facts())
        self.assertEqual(rep.entailment_gates["trend"]["verdict"], "ok")
        self.assertEqual(res.decision, "ENTER")
        for st in ("INSUFFICIENT", "UNDETERMINED", "ESTABLISHED_DOWN"):
            res, _ = self._validate(ans, stub_facts("ESTABLISHED_UP", st))
            self.assertNotEqual(res.decision, "ENTER", st)


class PacketTests(unittest.TestCase):
    def test_compact_knowledge_does_not_credit_the_teacher_with_a_group_members_words(self):
        text = (REPO / "docs/COMPACT_V1_KNOWLEDGE.md").read_text(encoding="utf-8")
        # g#25936/26354/26369 are messages of the group member "Mod", not of Abu Abdullah (raw export, D-118)
        self.assertNotIn("g#25936", text)
        self.assertNotIn("إعادة شراء", text)
        self.assertIn("D-116", text)
        self.assertNotIn("daily == down", text)

    def test_host_facts_never_reach_the_model_view(self):
        dv = _dv2()
        from core.ai_decision_provider import build_blinded_ai_payload, build_ai_prompt  # noqa: PLC0415
        c = [x for x in dv.build_cases() if x["case_id"] == "DV2-1"][0]
        blinded = build_blinded_ai_payload("DV2-1", c["frames"], c["cutoff"], ltf_frame=15)
        view = json.dumps(dv.independent_view(blinded))
        prompt = build_ai_prompt(blinded)  # legacy prompt: must not gain any of the new host facts either
        for leaked in ("ESTABLISHED_UP", "ESTABLISHED_DOWN", "CORRECTIVE_IN_UPTREND", "UNDETERMINED", "structural_trend", "swing_highs", "D-116"):
            self.assertNotIn(leaked, view)
            self.assertNotIn(leaked, prompt)
        self.assertNotIn("INSUFFICIENT", view)
        self.assertNotIn("host_facts", blinded)


if __name__ == "__main__":
    unittest.main()
