"""Decision-turn guard and guarded exchange turn: offline lifecycle tests ($0.00, no inference)."""
from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

from core.decision_turn_guard import DecisionTurnGuard, run_guarded_exchange_turn
from core.role_b_file_exchange import ReplayFileExchangeHost, atomic_write_json
from core.role_b_isolation import ensure_role_b_context, unlock_inputs_for_staging
import core.test_role_b_file_exchange as trbx
import core.test_rule_polarity as trp

TERM_DIR = str(Path(__file__).resolve().parents[1] / "terminal")
if TERM_DIR not in sys.path:
    sys.path.insert(0, TERM_DIR)
from server import Lab  # noqa: E402

OK = {"ok": True, "status": "completed"}



from core.test_structural_trend import stub_facts as _stub  # noqa: E402

# Validator-mechanics stubs for the guard tests (D-116); real structure is tested in test_structural_trend.
UP_FACTS, DOWN_FACTS = _stub(), _stub("ESTABLISHED_DOWN")

class Clock:
    def __init__(self, t: float = 1_000.0) -> None:
        self.t = t

    def __call__(self) -> float:
        return self.t


class DecisionTurnGuardTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        trp.PolarityTests.setUpClass.__func__(cls)  # reuse the synthetic ENTER and downtrend fixtures

    _good = trp.PolarityTests._good

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.state = self.root / "host_state"
        self.sub_dir = self.root / "submissions"
        self.sub_dir.mkdir()
        self.clock = Clock()

    def _guard(self):
        return DecisionTurnGuard(self.state, "run1", clock=self.clock)

    def _open(self, g, cid="C1", timeout=60.0):
        sub = self.sub_dir / f"{cid}.json"
        g.open_turn(cid, 123, timeout, sub)
        return sub

    def _write(self, sub, obj):
        sub.write_text(json.dumps(obj, ensure_ascii=False), encoding="utf-8")

    # --- accepted path ---------------------------------------------------
    def test_valid_v2_enter_is_accepted_once(self):
        g = self._guard()
        sub = self._open(g)
        self._write(sub, self._good())
        out = g.accept("C1", OK, self.blinded, self.obs, host_facts=UP_FACTS)
        self.assertTrue(out.accepted, out.reasons)
        self.assertEqual(out.gated_decision, "ENTER")
        self.assertTrue(out.enter_candidate)
        dup = g.accept("C1", OK, self.blinded, self.obs, host_facts=UP_FACTS)
        self.assertFalse(dup.accepted)
        self.assertIn("duplicate", dup.reasons[0])

    def test_legacy_unversioned_response_never_enters(self):
        g = self._guard()
        sub = self._open(g)
        obj = self._good()
        del obj["contract_version"]
        self._write(sub, obj)
        out = g.accept("C1", OK, self.blinded, self.obs, host_facts=UP_FACTS)
        self.assertFalse(out.enter_candidate)
        self.assertTrue(any("contract_version" in r for r in out.reasons))

    def test_correct_no_trade_on_present_disqualifier_is_accepted(self):
        g = self._guard()
        sub = self._open(g)
        obj = self._good(self.dblinded)
        obj["decision"] = "NO_TRADE"
        obj["proposed_levels"] = {"entry": None, "stop": None, "target": None}
        for it in obj["mandatory_rule_evaluation"]:
            if it["rule_id"] == "zone.downtrend":
                it["status"] = "PRESENT"
        self._write(sub, obj)
        out = g.accept("C1", OK, self.dblinded, self.dobs, host_facts=DOWN_FACTS)
        self.assertTrue(out.accepted, out.reasons)
        self.assertEqual(out.gated_decision, "NO_TRADE")
        self.assertFalse(out.enter_candidate)

    # --- lateness, interruption, staleness ---------------------------------
    def test_late_submission_is_fenced_and_never_usable(self):
        g = self._guard()
        sub = self._open(g, timeout=30)
        self._write(sub, self._good())
        self.clock.t += 31
        out = g.accept("C1", OK, self.blinded, self.obs, host_facts=UP_FACTS)
        self.assertFalse(out.accepted)
        self.assertIn("late", out.reasons[0])
        self.assertTrue(g.is_fenced("C1"))
        self.clock.t -= 31  # even if the clock went back, a fenced turn stays dead
        self.assertFalse(g.accept("C1", OK, self.blinded, self.obs, host_facts=UP_FACTS).accepted)

    def test_timeout_callback_fences_before_any_late_file(self):
        g = self._guard()
        sub = self._open(g)
        inv = g.run_turn("C1", lambda cb: (cb("timeout"), {"ok": False, "status": "timeout"})[1])
        self._write(sub, self._good())  # model kept running and wrote later
        out = g.accept("C1", inv, self.blinded, self.obs, host_facts=UP_FACTS)
        self.assertFalse(out.accepted)
        self.assertIn("fenced", out.reasons[0])

    def test_completed_callback_followed_by_failed_status_is_rejected(self):
        g = self._guard()
        sub = self._open(g)
        self._write(sub, self._good())
        out = g.accept("C1", {"ok": False, "status": "terminated_security_violation"}, self.blinded, self.obs, host_facts=UP_FACTS)
        self.assertFalse(out.accepted)
        self.assertTrue(g.is_fenced("C1"))

    def test_interrupt_fences_and_propagates(self):
        g = self._guard()
        self._open(g)

        def boom(cb):
            raise KeyboardInterrupt

        with self.assertRaises(KeyboardInterrupt):
            g.run_turn("C1", boom)
        self.assertTrue(g.is_fenced("C1"))

    def test_host_kill_mid_turn_is_fenced_on_restart(self):
        g = self._guard()
        sub = self._open(g)
        self._write(sub, self._good())
        del g  # simulated kill: no close, no fence was written
        g2 = self._guard()
        self.assertEqual(g2.recovered, ["C1"])
        self.assertFalse(g2.accept("C1", OK, self.blinded, self.obs, host_facts=UP_FACTS).accepted)

    def test_stale_file_before_open_and_reopen_are_refused(self):
        g = self._guard()
        sub = self.sub_dir / "C2.json"
        self._write(sub, self._good())
        with self.assertRaises(RuntimeError):
            g.open_turn("C2", 123, 60, sub)
        self._open(g, "C3")
        with self.assertRaises(RuntimeError):
            self._guard().open_turn("C3", 123, 60, self.sub_dir / "other.json")

    def test_unopened_turn_and_missing_file_fail_closed(self):
        g = self._guard()
        self.assertFalse(g.accept("NEVER", OK, self.blinded, self.obs, host_facts=UP_FACTS).accepted)
        self._open(g)
        out = g.accept("C1", OK, self.blinded, self.obs, host_facts=UP_FACTS)
        self.assertEqual(out.reasons, ["no_submission_file"])
        self.assertTrue(g.is_fenced("C1"))

    def test_duplicate_across_restart(self):
        g = self._guard()
        sub = self._open(g)
        self._write(sub, self._good())
        self.assertTrue(g.accept("C1", OK, self.blinded, self.obs, host_facts=UP_FACTS).accepted)
        self.assertFalse(self._guard().accept("C1", OK, self.blinded, self.obs, host_facts=UP_FACTS).accepted)

    def test_validates_a_snapshot_and_records_its_hash(self):
        g = self._guard()
        sub = self._open(g)
        self._write(sub, self._good())
        out = g.accept("C1", OK, self.blinded, self.obs, host_facts=UP_FACTS)
        snaps = list(g.dir.glob("C1.submission.*.json"))
        self.assertEqual(len(snaps), 1)
        sub.write_text("{}", encoding="utf-8")  # an overwrite after acceptance changes nothing
        closed = json.loads((g.dir / "C1.closed.json").read_text())
        self.assertEqual(closed["submission_sha256"], out.submission_sha256)
        self.assertEqual(closed["gated_decision"], "ENTER")

    def test_state_is_outside_role_b_tree(self):
        ctx = ensure_role_b_context(self.root / "pilot")
        g = DecisionTurnGuard(ctx.pilot_root / "host_state", "r")
        self.assertFalse(g.dir.is_relative_to(ctx.workspace_dir))

    def test_gates_still_enforced_through_the_guard(self):
        # numerical levels, deterministic override and polarity all still apply
        cases = []
        bad_levels = self._good()
        bad_levels["proposed_levels"]["stop"] = bad_levels["proposed_levels"]["entry"] * 0.9
        cases.append(("levels", bad_levels, self.blinded, self.obs))
        unmet = self._good()
        for it in unmet["mandatory_rule_evaluation"]:
            if it["rule_id"] == "method.stop":
                it["status"] = "NOT_MET"
        cases.append(("requirement", unmet, self.blinded, self.obs))
        insufficient = self._good()
        for it in insufficient["mandatory_rule_evaluation"]:
            if it["rule_id"] == "zone.seller":
                it["status"] = "INSUFFICIENT"
        cases.append(("unknown_disqualifier", insufficient, self.blinded, self.obs))
        cases.append(("downtrend_absent_claim", self._good(self.dblinded), self.dblinded, self.dobs))
        expected_reason = {"levels": "levels", "requirement": "method.stop", "unknown_disqualifier": "zone.seller",
                           "downtrend_absent_claim": "zone.downtrend"}
        g = self._guard()
        for i, (name, obj, b, o) in enumerate(cases):
            sub = self._open(g, f"G{i}")
            self._write(sub, obj)
            out = g.accept(f"G{i}", OK, b, o, host_facts=DOWN_FACTS if b is self.dblinded else UP_FACTS)
            self.assertTrue(out.accepted, (name, out.reasons))  # recorded, not a guard failure
            self.assertFalse(out.enter_candidate, name)
            self.assertFalse(any(r.startswith("guard_error") for r in out.reasons), name)
            self.assertTrue(any(expected_reason[name] in r for r in out.reasons), (name, out.reasons))


class GuardedExchangeTurnTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.ctx = ensure_role_b_context(self.root / "pilot")
        self.addCleanup(lambda: unlock_inputs_for_staging(self.ctx.inputs_dir))
        manifest, self.cut, _ = trbx.RoleBFileExchangeTests._build_session(None, self.root)
        self.lab = Lab(manifest, self.cut, self.root / "j.jsonl", event_mode=True, discovery_mode=True)

    def _host(self):
        h = ReplayFileExchangeHost(self.lab, self.ctx, session_id="G", exchange_name="gx", durable_request_ledger=True)
        h.stage_step_state()
        return h

    def _late_request(self, host, rid):
        unlock_inputs_for_staging(self.ctx.inputs_dir)
        atomic_write_json(host.requests_dir / f"{rid}.json", {
            "request_id": rid, "cutoff_ms": self.cut,
            "actions": [{"op": "submit_analysis", "symbol": "US:AAA", "cutoff": self.cut, "decision": "candidate", "note": "x"},
                        {"op": "finish_step", "cutoff": self.cut}],
        })

    def test_timeout_fences_before_draining_late_request(self):
        host = self._host()
        before = len(self.lab._journal_entries())

        def invoke(cb):
            self._late_request(host, "late_a")  # written while the turn was running out of time
            cb("timeout")
            return {"ok": False, "status": "timeout"}

        out = run_guarded_exchange_turn(host, self.cut, invoke)
        self.assertFalse(out["ok"])
        self.assertIn("fenced", out["drained"][0]["error"])
        self.assertEqual(len(self.lab._journal_entries()), before)
        self.assertNotEqual(self.lab.agent_cutoff, self.cut)

    def test_completed_but_unfinished_step_is_fenced(self):
        host = self._host()
        out = run_guarded_exchange_turn(host, self.cut, lambda cb: dict(OK))
        self.assertFalse(out["finished"])
        self.assertIn(self.cut, host.fenced_cutoffs)

    def test_completed_turn_is_served(self):
        host = self._host()

        def invoke(cb):
            unlock_inputs_for_staging(self.ctx.inputs_dir)
            atomic_write_json(host.requests_dir / "ok_1.json", {"request_id": "ok_1", "cutoff_ms": self.cut,
                                                               "actions": [{"op": "finish_step", "cutoff": self.cut}]})
            return dict(OK)

        out = run_guarded_exchange_turn(host, self.cut, invoke)
        self.assertTrue(out["ok"])
        self.assertEqual(out["drained"][0]["request_id"], "ok_1")
        self.assertNotIn("fenced", json.dumps(out["drained"]))

    def test_host_kill_mid_turn_fences_cutoff_on_restart(self):
        host = self._host()
        (host.fence_dir).mkdir(parents=True, exist_ok=True)
        atomic_write_json(host.fence_dir / f"{self.cut}.open.json", {"cutoff_ms": self.cut})  # killed mid-turn
        restarted = self._host()
        self.assertIn(self.cut, restarted.fenced_cutoffs)
        self._late_request(restarted, "late_b")
        self.assertIn("fenced", restarted.drain_pending_requests()[0]["error"])

    def test_interrupt_fences_and_propagates(self):
        host = self._host()

        def invoke(cb):
            raise KeyboardInterrupt

        with self.assertRaises(KeyboardInterrupt):
            run_guarded_exchange_turn(host, self.cut, invoke)
        self.assertIn(self.cut, host.fenced_cutoffs)

    def test_non_final_round_leaves_step_open_and_legacy_host_is_refused(self):
        host = self._host()
        out = run_guarded_exchange_turn(host, self.cut, lambda cb: dict(OK), final_round=False)
        self.assertNotIn(self.cut, host.fenced_cutoffs)
        self.assertTrue(out["ok"])
        legacy = ReplayFileExchangeHost(self.lab, self.ctx, session_id="L", exchange_name="lx")
        self.assertIsNone(legacy.request_ledger_dir)  # frozen runners keep their old behaviour
        with self.assertRaises(ValueError):
            run_guarded_exchange_turn(legacy, self.cut, lambda cb: dict(OK))

    def test_duplicate_request_refused_after_restart_even_if_ack_deleted(self):
        host = self._host()
        unlock_inputs_for_staging(self.ctx.inputs_dir)
        atomic_write_json(host.requests_dir / "d1.json", {"request_id": "d1", "cutoff_ms": self.cut,
                                                         "actions": [{"op": "submit_analysis", "symbol": "US:AAA", "cutoff": self.cut, "decision": "wait", "note": "n"}]})
        self.assertTrue(host.drain_pending_requests()[0]["all_ok"])
        (host.ack_dir / "d1.ack.json").unlink()  # Role B can write here; the host ledger cannot be touched
        before = len(self.lab._journal_entries())
        again = self._host().drain_pending_requests()
        self.assertIn("duplicate", again[0]["error"])
        self.assertEqual(len(self.lab._journal_entries()), before)


class FreshCaseBuilderTests(unittest.TestCase):
    def test_fresh_cases_have_expected_deterministic_status_and_no_htf_engulfing(self):
        scripts = str(Path(__file__).resolve().parents[1] / "scripts")
        if scripts not in sys.path:
            sys.path.insert(0, scripts)
        import run_dev_validation_v2 as dv  # noqa: PLC0415

        want = {"ENTER": "QUALIFIED", "NO_TRADE": "REJECTED", "ABSTAIN": "ABSTAIN"}
        cases = dv.build_cases()
        self.assertEqual([c["expected"] for c in cases], ["ENTER", "NO_TRADE", "NO_TRADE", "ABSTAIN"])
        for c in cases:
            self.assertEqual(c["obs"].status, want[c["expected"]], c["case_id"])
            self.assertFalse(c["htf_bearish_engulfing_inclusive"], c["case_id"])
        # independent view withholds derived conclusions but keeps the host payload intact
        from core.ai_decision_provider import build_blinded_ai_payload  # noqa: PLC0415

        c = cases[0]
        blinded = build_blinded_ai_payload(c["case_id"], c["frames"], c["cutoff"], ltf_frame=15)
        view = json.dumps(dv.independent_view(blinded))
        for leaked in ("htf_structure", "completed_pattern", "rr_to_nearest_seller", "htf_retested", "broken_at", "QUALIFIED"):
            self.assertNotIn(leaked, view)
        self.assertIn("completed_pattern", blinded)
        # the builder patch is undone afterwards
        import core.test_v1_integration as tvi  # noqa: PLC0415
        self.assertEqual(tvi._build_uptrend_daily_with_broken_high(18)[0][12]["o"], 106.5)


def _correct_answer(case, blinded):
    """A correct v2 answer for each fresh case, built from host facts (test-only stand-in for a model)."""
    holder = type("H", (), {})()
    holder.blinded = blinded
    if case["expected"] == "ABSTAIN":
        item = lambda rid, role, st: {"rule_id": rid, "role": role, "status": st, "evidence_ids": ["MKT-OBS"], "basis": "b"}
        return {
            "contract_version": "v2_polarity",
            "verified_observations": {"htf_structure": "insufficient", "buyer_zone_id": None, "seller_zone_id": None, "pattern_id": None, "volume_assessment": "n"},
            "methodological_interpretation": {"htf_context_summary": "a", "zone_quality_assessment": "b", "pattern_context_assessment": "c"},
            "mandatory_rule_evaluation": [item("zone.broken_high", "REQUIREMENT", "INSUFFICIENT"), item("zone.downtrend", "DISQUALIFIER", "INSUFFICIENT")],
            "opposing_evidence": [], "disqualifying_conditions": [],
            "contradiction_check": {"has_contradiction": False, "notes": "ok"},
            "decision": "ABSTAIN", "supporting_evidence_ids": ["MKT-OBS"], "supporting_rule_ids": ["zone.broken_high"],
            "proposed_levels": {"entry": None, "stop": None, "target": None}, "explanation_ar": trp.AR,
        }
    obj = trp.PolarityTests._good(holder)
    if case["expected"] == "NO_TRADE":
        obj["decision"] = "NO_TRADE"
        obj["proposed_levels"] = {"entry": None, "stop": None, "target": None}
        # DV2-3: the wide stop fails the requirement and the larger risk puts the seller inside 2R
        flips = {"DV2-2": {"zone.seller": "PRESENT"}, "DV2-3": {"method.stop": "NOT_MET", "zone.seller": "PRESENT"}}[case["case_id"]]
        for it in obj["mandatory_rule_evaluation"]:
            it["status"] = flips.get(it["rule_id"], it["status"])
    return obj


class FakeController:
    """Stands in for RoleBController: writes a prepared answer, never calls a model."""

    def __init__(self, ctx, answers, *, status="completed", model="claude-sonnet-5-5-medium"):
        self.ctx, self.answers, self.status, self.model = ctx, answers, status, model
        self.invocation_ledger = []

    def invoke_once(self, dedup_key, title, prompt, on_finish_or_timeout=None):
        cid = dedup_key.replace("DEVV2_", "")
        sub = self.ctx.submissions_dir / "dev_v2" / f"{cid}_decision.json"
        sub.write_text(json.dumps(self.answers[cid], ensure_ascii=False), encoding="utf-8")
        self.invocation_ledger.append(dedup_key)
        if on_finish_or_timeout:
            on_finish_or_timeout("completed" if self.status == "completed" else "timeout")
        return {"ok": self.status == "completed", "status": self.status, "observed_models": [self.model],
                "security_audit": {"security_passed": True, "tool_calls_count": 3}, "latency_seconds": 10.0,
                "output_tokens": 1000, "input_tokens": 20000}

    def archive_conversation(self, cid):
        pass


class DevValidationRunnerEndToEndTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        scripts = str(Path(__file__).resolve().parents[1] / "scripts")
        if scripts not in sys.path:
            sys.path.insert(0, scripts)
        import run_dev_validation_v2 as dv  # noqa: PLC0415
        from core.ai_decision_provider import build_blinded_ai_payload  # noqa: PLC0415

        cls.dv = dv
        cls.cases = dv.build_cases()
        cls.answers = {c["case_id"]: _correct_answer(c, build_blinded_ai_payload(c["case_id"], c["frames"], c["cutoff"], ltf_frame=15))
                       for c in cls.cases}
        cls.key = {c["case_id"]: {"expected": c["expected"]} for c in cls.cases}

    def setUp(self):
        # Runner-mechanics stub: every frame up-structured, so the frozen labels are reachable here.
        # Under the real D-116 facts DV2-1's ENTER is not reachable (test_structural_trend).
        orig = self.dv.host_facts_for
        self.dv.host_facts_for = lambda case: UP_FACTS
        self.addCleanup(setattr, self.dv, "host_facts_for", orig)

    def _ctx(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        ctx = ensure_role_b_context(Path(tmp.name) / "pilot")
        self.addCleanup(lambda: (ctx.inputs_dir.chmod(0o755), unlock_inputs_for_staging(ctx.inputs_dir)))
        return ctx

    def test_stage_then_authorized_run_passes_with_correct_answers(self):
        ctx = self._ctx()
        prep = self.dv.prepare_and_maybe_run(ctx, self.cases, self.key, run_cases=False)
        self.assertEqual(prep["staged"], ["DV2-1", "DV2-2", "DV2-3", "DV2-4"])
        with self.assertRaises(SystemExit):  # staging again is refused
            self.dv.prepare_and_maybe_run(ctx, self.cases, self.key, run_cases=False)
        summary = self.dv.prepare_and_maybe_run(ctx, self.cases, self.key, run_cases=True, controller=FakeController(ctx, self.answers))
        self.assertTrue(summary["passed"], json.dumps(summary["results"], ensure_ascii=False)[:2000])
        self.assertEqual([r["gated_decision"] for r in summary["results"]], ["ENTER", "NO_TRADE", "NO_TRADE", "ABSTAIN"])
        saved = json.loads((ctx.pilot_root / "owner_sealed_dev_v2" / "dev_v2_results.json").read_text())
        self.assertTrue(saved["passed"])
        with self.assertRaises(SystemExit):  # frozen results are never overwritten
            self.dv.prepare_and_maybe_run(ctx, self.cases, self.key, run_cases=True, controller=FakeController(ctx, self.answers))
        packet = json.loads((ctx.inputs_dir / "dev_v2" / "DV2-1.json").read_text())
        self.assertNotIn("completed_pattern", json.dumps(packet))
        self.assertNotIn("VOL-1", packet["output_contract"]["citable_evidence_ids"])

    def test_timeout_stops_the_run_and_keeps_the_evidence(self):
        ctx = self._ctx()
        summary = self.dv.prepare_and_maybe_run(ctx, self.cases, self.key, run_cases=True,
                                                controller=FakeController(ctx, self.answers, status="timeout"))
        self.assertFalse(summary["passed"])
        self.assertEqual(len(summary["results"]), 1)
        self.assertFalse(summary["results"][0]["accepted"])
        self.assertIn("fenced", summary["stopped_reason"])

    def test_unverified_served_model_fails_and_stops(self):
        ctx = self._ctx()
        summary = self.dv.prepare_and_maybe_run(ctx, self.cases, self.key, run_cases=True,
                                                controller=FakeController(ctx, self.answers, model="some-fallback-model"))
        self.assertFalse(summary["passed"])
        self.assertEqual(len(summary["results"]), 1)
        self.assertFalse(summary["results"][0]["served_model_verified"])

    def test_wrong_polarity_answer_fails(self):
        ctx = self._ctx()
        bad = json.loads(json.dumps(self.answers))
        for it in bad["DV2-1"]["mandatory_rule_evaluation"]:
            if it["rule_id"] == "zone.downtrend":
                it["status"] = "NOT_MET"  # the ERR-023 vocabulary
        summary = self.dv.prepare_and_maybe_run(ctx, self.cases, self.key, run_cases=True, controller=FakeController(ctx, bad))
        self.assertFalse(summary["results"][0]["pass"])
        self.assertNotEqual(summary["results"][0]["gated_decision"], "ENTER")


if __name__ == "__main__":
    unittest.main()
