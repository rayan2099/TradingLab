"""Offline integration tests for the research runner: real Lab, exchange, guard; scripted fake controller."""
import json
import re
import shutil
import tempfile
import unittest
from datetime import date, datetime, timedelta
from pathlib import Path

from core.historical_investigation import (ResearchExchangeHost, map_declared_zones, run_investigation,
                                           stop_condition)
from core.role_b_file_exchange import ET, Lab
from core.role_b_isolation import ensure_role_b_context

SYM = "US:AAA"
FORBIDDEN_TEXT = ("ESTABLISHED_UP", "ESTABLISHED_DOWN", "CORRECTIVE_IN_UPTREND", "screening", "advisory_events",
                  "eligible", "engine_match", "engine_status", "entailment", "gated_decision", "NO_CANDIDATE")


def _dataset(path: Path, days: int = 14):
    rows, sessions, d, n = [], [], date(2026, 7, 6), 0
    while len(sessions) < days:
        if d.weekday() < 5:
            start = int(datetime(d.year, d.month, d.day, 9, 30, tzinfo=ET).timestamp() * 1000)
            end = start + 390 * 60_000
            sessions.append({"start": start, "end": end})
            for t in range(start, end, 300_000):
                base = 20 + n * 0.002 + ((n // 40) % 2) * 0.3
                rows.append({"t": t, "o": base, "h": base + 0.05, "l": base - 0.05, "c": base + 0.01, "v": 1000})
                n += 1
        d += timedelta(days=1)
    path.write_text(json.dumps({"symbol": "AAA", "source": "offline test bars", "sessions": sessions, "rows": rows}))
    return rows


def _decision(kind="NO_TRADE"):
    return {
        "verified_observations": {"htf_structure": "x", "buyer_zone_id": None, "seller_zone_id": None,
                                  "pattern_id": None, "volume_assessment": "x"},
        "methodological_interpretation": {"htf_context_summary": "x", "zone_quality_assessment": "x",
                                          "pattern_context_assessment": "x"},
        "contract_version": "v2_polarity", "mandatory_rule_evaluation": [], "opposing_evidence": [],
        "disqualifying_conditions": [], "contradiction_check": {"has_contradiction": False, "notes": ""},
        "decision": kind, "supporting_evidence_ids": ["MKT-OBS"], "supporting_rule_ids": ["pattern.fakey"],
        "proposed_levels": {"entry": None, "stop": None, "target": None},
        "explanation_ar": "لا يوجد نموذج مكتمل داخل منطقة المشتري لذلك ننتظر", "declared_zones": [],
    }


class FakeController:
    """Scripted stand-in: writes the next request file. Never starts a process or network call."""

    def __init__(self, script, status="completed", served=True):
        self.script, self.status, self.served, self.prompts, self.reads = list(script), status, served, [], []

    def invoke_once(self, key, title, prompt, *, on_finish_or_timeout, read_files, write_file):
        self.prompts.append(prompt)
        self.reads.append(list(read_files))
        cut = int(re.search(r'"cutoff_ms": (\d+)', prompt).group(1))
        actions = self.script.pop(0)(cut)
        Path(write_file).write_text(json.dumps({"request_id": key, "cutoff_ms": cut, "actions": actions}))
        on_finish_or_timeout(self.status)
        return {"ok": self.status == "completed", "status": self.status, "served_model_verified": self.served}


class ResearchRunnerTests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(self._cleanup)
        rows = _dataset(self.tmp / "AAA.json")
        import hashlib
        manifest = [{"market": "US", "symbol": "AAA", "path": str(self.tmp / "AAA.json"),
                     "sha256": hashlib.sha256((self.tmp / "AAA.json").read_bytes()).hexdigest()}]
        self.start = rows[78 * 10 + 11]["t"] + 300_000
        self.lab = Lab(manifest, self.start, self.tmp / "journal.jsonl", discovery_mode=True)
        self.ctx = ensure_role_b_context(self.tmp / "pilot")
        self.host = ResearchExchangeHost(self.lab, self.ctx, "t1", manifest=manifest)

    def _cleanup(self):
        for p in self.tmp.rglob("*"):
            if not p.is_symlink():
                p.chmod(0o755 if p.is_dir() else 0o644)
        shutil.rmtree(self.tmp, ignore_errors=True)

    def _chart(self, cut):
        return [{"op": "get_chart", "symbol": SYM, "frame": 60, "limit": 80, "render_png": True}]

    def _decide(self, kind="NO_TRADE"):
        return lambda cut: [{"op": "submit_decision", "symbol": SYM, "decision": _decision(kind)},
                            {"op": "finish_step", "cutoff": cut}]

    def _records(self):
        return {p.stem: json.loads(p.read_text()) for p in self.host.record_dir.glob("s*-*.json")}

    def _model_visible(self):
        return "".join(p.read_text(encoding="utf-8") for p in self.ctx.inputs_dir.rglob("*.json"))

    def test_investigate_decide_and_revisit_after_advance(self):
        ctrl = FakeController([self._chart, self._decide(), self._decide("ABSTAIN")])
        out = run_investigation(self.host, ctrl, steps=2, rounds_per_step=2, advance_minutes=60)
        self.assertEqual([s["finished"] for s in out["steps"]], [True, True])
        self.assertEqual(sorted(self._records()), ["s0-US_AAA", "s1-US_AAA"])
        self.assertEqual(self._records()["s1-US_AAA"]["model_decision"], "ABSTAIN")
        self.assertEqual(self.lab.cutoff, self.start + 3_600_000)
        self.assertEqual(out["orders_executed"], 0)
        # round 2 could read the chart response and image from round 1
        names = [p.name for p in ctrl.reads[1]]
        self.assertTrue(any(n.endswith(".png") for n in names) and "t1_s0_r0.json" in names)
        # the second step carries only the model's own earlier decision
        state = json.loads((self.host.in_dir / "step_state.json").read_text())
        self.assertEqual(state["your_previous_decisions"][SYM]["decision"], "ABSTAIN")

    def test_nothing_privileged_or_future_is_visible(self):
        ctrl = FakeController([self._chart, self._decide()])
        run_investigation(self.host, ctrl, steps=1, rounds_per_step=2, advance_minutes=60)
        text = self._model_visible()
        for word in FORBIDDEN_TEXT:
            self.assertNotIn(word, text, word)
        resp = json.loads((self.host.responses_dir / "t1_s0_r0.json").read_text())
        last = resp["results"][0]["chart"]["bars"][-1].split(",")[0]
        limit = datetime.fromtimestamp(self.start / 1000.0, tz=ET).strftime("%Y-%m-%d %H:%M")
        self.assertLess(last, limit)
        reply = json.loads((self.host.responses_dir / "t1_s0_r1.json").read_text())["results"][0]
        self.assertEqual(reply, {"op": "submit_decision", "ok": True, "recorded": True})
        self.assertIn("host_only", self._records()["s0-US_AAA"])

    def test_finish_step_beside_a_data_request_does_not_close_the_step(self):
        # dev run 01: six get_chart actions plus finish_step closed the step before any chart was read
        def charts_then_finish(cut):
            return [*({"op": "get_chart", "symbol": SYM, "frame": f, "limit": 40, "render_png": False}
                      for f in (1440, 60)), {"op": "finish_step", "cutoff": cut}]

        ctrl = FakeController([charts_then_finish, self._decide()])
        out = run_investigation(self.host, ctrl, steps=1, rounds_per_step=2, advance_minutes=60)
        first = json.loads((self.host.responses_dir / "t1_s0_r0.json").read_text())["results"]
        self.assertEqual([r["ok"] for r in first], [True, True, False])
        self.assertEqual(len(ctrl.prompts), 2)
        self.assertEqual(sorted(self._records()), ["s0-US_AAA"])
        self.assertTrue(out["steps"][0]["finished"])

    def test_call_budget_marks_the_final_call_and_absent_without_15m_is_recorded(self):
        decision = {**_decision(), "mandatory_rule_evaluation": [
            {"rule_id": "pattern.fakey", "role": "REQUIREMENT", "status": "NOT_MET", "evidence_ids": [], "basis": "x"}]}

        class Budgeted(FakeController):
            max_calls, calls_made = 2, 0

            def invoke_once(self, *a, **k):
                self.calls_made += 1
                return super().invoke_once(*a, **k)

        ctrl = Budgeted([self._chart, lambda c: [{"op": "submit_decision", "symbol": SYM, "decision": decision},
                                                 {"op": "finish_step", "cutoff": c}]])
        out = run_investigation(self.host, ctrl, steps=4, rounds_per_step=4, advance_minutes=60)
        self.assertEqual(len(ctrl.prompts), 2)
        self.assertIn("whole session: 2", ctrl.prompts[0])
        self.assertNotIn("LAST round", ctrl.prompts[0])
        self.assertIn("LAST round", ctrl.prompts[1])
        self.assertEqual(out["stopped_reason"], "call_budget_reached")
        self.assertEqual(self._records()["s0-US_AAA"]["investigation"],
                         {"frames_shown_at_this_cutoff": [60], "pattern_fakey_status": "NOT_MET",
                          "pattern_called_absent_without_15m": True})

    def test_no_new_cutoff_is_opened_with_a_single_call_left(self):
        class Budgeted(FakeController):
            max_calls, calls_made = 4, 0

            def invoke_once(self, *a, **k):
                self.calls_made += 1
                return super().invoke_once(*a, **k)

        ctrl = Budgeted([self._chart, self._chart, self._decide()])
        out = run_investigation(self.host, ctrl, steps=4, rounds_per_step=4, advance_minutes=60)
        self.assertEqual(len(ctrl.prompts), 3)
        self.assertEqual(out["stopped_reason"], "too_few_calls_to_revisit")
        self.assertEqual(self.lab.cutoff, self.start)

    def test_paper_intent_and_events_refused(self):
        ctrl = FakeController([lambda c: [{"op": "submit_paper_intent", "symbol": SYM}, {"op": "get_events"},
                                          {"op": "finish_step", "cutoff": c}]])
        run_investigation(self.host, ctrl, steps=1, rounds_per_step=1, advance_minutes=60)
        res = json.loads((self.host.responses_dir / "t1_s0_r0.json").read_text())["results"]
        self.assertEqual([r["ok"] for r in res], [False, False, True])
        self.assertEqual(self.lab.proposals, {})

    def test_timeout_fences_step_and_late_request_is_refused(self):
        ctrl = FakeController([self._decide()], status="timeout")
        out = run_investigation(self.host, ctrl, steps=2, rounds_per_step=2, advance_minutes=60)
        self.assertEqual(out["stopped_reason"], "invocation_timeout")
        self.assertEqual(self._records(), {})
        self.assertIn(self.start, self.host.fenced_cutoffs)
        restarted = ResearchExchangeHost(self.lab, self.ctx, "t1")
        self.assertIn(self.start, restarted.fenced_cutoffs)

    def test_unverified_served_model_is_not_accepted(self):
        ctrl = FakeController([self._decide()], served=False)
        out = run_investigation(self.host, ctrl, steps=1, rounds_per_step=1, advance_minutes=60)
        self.assertEqual(out["stopped_reason"], "invocation_served_model_unverified")
        self.assertEqual(self._records(), {})

    def test_unsupported_enter_is_never_usable_and_first_decision_stands(self):
        ctrl = FakeController([lambda c: [{"op": "submit_decision", "symbol": SYM, "decision": _decision("ENTER")},
                                          {"op": "submit_decision", "symbol": SYM, "decision": _decision()},
                                          {"op": "finish_step", "cutoff": c}]])
        run_investigation(self.host, ctrl, steps=1, rounds_per_step=1, advance_minutes=60)
        rec = self._records()["s0-US_AAA"]
        self.assertEqual(rec["model_decision"], "ENTER")
        self.assertNotEqual(rec["gated_decision"], "ENTER")
        self.assertFalse(rec["order_executed"])
        res = json.loads((self.host.responses_dir / "t1_s0_r0.json").read_text())["results"]
        self.assertFalse(res[1]["ok"])

    def test_a_zone_the_engine_lacks_is_recorded_as_engine_relative(self):
        dec = _decision()
        dec["declared_zones"] = [{"id": "BZ-1", "side": "buyer", "timeframe": "60m", "lo": 1.0, "hi": 2.0}]
        dec["supporting_evidence_ids"] = ["BZ-1", "MKT-OBS"]
        ctrl = FakeController([lambda c: [{"op": "submit_decision", "symbol": SYM, "decision": dec},
                                          {"op": "finish_step", "cutoff": c}]])
        run_investigation(self.host, ctrl, steps=1, rounds_per_step=1, advance_minutes=60)
        rec = self._records()["s0-US_AAA"]
        self.assertEqual(rec["gated_decision"], "NO_TRADE")
        self.assertEqual(rec["engine_relative"]["entailment"], "fail")
        self.assertEqual(rec["zone_mapping"][0]["edges_are_printed_prices"], False)
        self.assertEqual(rec["model_submission"]["supporting_evidence_ids"], ["BZ-1", "MKT-OBS"])

    def test_no_default_controller(self):
        with self.assertRaises(ValueError):
            run_investigation(self.host, None, steps=1, rounds_per_step=1, advance_minutes=60)


class StopConditionTests(unittest.TestCase):
    def test_only_integrity_and_envelope_problems_stop_the_batch(self):
        ok = {"harness": "claude_code_cli", "served_model_verified": True, "billing": {"using_overage": False},
              "input_tokens": 20_000, "output_tokens": 9_000}
        self.assertIsNone(stop_condition(ok))
        self.assertEqual(stop_condition({**ok, "billing": None}), "billing_unverified_or_overage")
        self.assertEqual(stop_condition({**ok, "billing": {"using_overage": True}}), "billing_unverified_or_overage")
        self.assertEqual(stop_condition({**ok, "served_model_verified": False}), "served_model_unverified")
        self.assertEqual(stop_condition({**ok, "input_tokens": 90_000}), "resource_envelope_breach_input_tokens")


class ZoneMappingTests(unittest.TestCase):
    def test_model_ids_are_mapped_by_price_never_by_name(self):
        blinded = {"buyer_zones": [{"evidence_id": "BZ-1", "timeframe": "60m", "lo": 10.0, "hi": 10.5},
                                   {"evidence_id": "BZ-2", "timeframe": "60m", "lo": 12.0, "hi": 12.4}],
                   "seller_zones": []}
        frames = {60: [{"o": 12.0, "h": 12.4, "l": 12.0, "c": 12.1}]}
        dec = {"declared_zones": [{"id": "BZ-1", "timeframe": "60m", "lo": 12.0, "hi": 12.4},
                                  {"id": "SZ-1", "timeframe": "60m", "lo": 99.0, "hi": 100.0}],
               "supporting_evidence_ids": ["BZ-1", "SZ-1", "BZ-2"]}
        mapped, rows = map_declared_zones(dec, blinded, frames)
        self.assertEqual(mapped["supporting_evidence_ids"], ["BZ-2", "SZ-UNMATCHED-2", "BZ-UNDECLARED"])
        self.assertEqual([r["edges_are_printed_prices"] for r in rows], [True, False])


if __name__ == "__main__":
    unittest.main()
