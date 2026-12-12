"""Offline regression for the production intelligence correction (owner assignment 2026-12-12; docs/atie/PRODUCTION_INTELLIGENCE_CORRECTION.md).

Newly generated synthetic fixtures only (two synthetic symbols). NO model, NO network, NO exam question or answer. Every test drives the real production loop (`atie.loop.Examination`) with a scripted reply
function, so each test measures how the PRODUCTION PATH handles a reply. None of it shows how a real model behaves, and none of it is evidence of profitability or of improved intelligence."""
import json
import tempfile
import unittest
from pathlib import Path

from atie import contract as C
from atie import investigation as INV
from atie import metrics as M
from atie.config import ATIEConfig
from atie.tests import agents as A
from atie.tests.test_atie import build, run as _run


def run(td, script, cfg=None, **kw):
    return _run(td, script, cfg=cfg or ATIEConfig(), **kw)         # production defaults: corrections ON


def rows(ex, kind):
    return [r["payload"] for r in ex.journal.rows if r["kind"] == kind]


def decision(summary="s", focus=("AAA",), kind="CONFIRMED_NEGATIVE", **kw):
    return json.dumps({"summary": summary, "focus": list(focus), "uncertainty": {"kind": kind, "missing": kw.pop("missing", [])}, "notes_for_next_tick": "n", **kw})


CANDLES_AAA = json.dumps({"requests": [{"tool": "market", "symbol": "AAA", "op": "candles", "frame": 15, "n": 4}]})


class Base(unittest.TestCase):
    def setUp(self):
        self._td = tempfile.TemporaryDirectory(); self.td = Path(self._td.name)

    def tearDown(self):
        self._td.cleanup()


class InvestigationFacts(Base):
    def test_valid_examined_symbol_is_never_followed_up_and_no_tool_is_forced(self):
        def agent(m, n):
            return decision("AAA read") if m[-1]["content"].startswith("RESULTS:") else CANDLES_AAA
        ex, _, _, _ = run(self.td, agent, max_ticks=3)
        self.assertEqual([t.calls for t in ex.ticks], [2, 2, 2]); self.assertEqual(ex.stats["coverage_nudges"], 0)
        self.assertEqual({b["basis"]["label"] for b in rows(ex, "decision")}, {"NO_TRADE_EVIDENCED"})

    def test_a_decision_that_names_nothing_and_requests_nothing_is_accepted_untouched(self):
        ex, _, _, _ = run(self.td, lambda m, n: decision("nothing in the brief stands out", focus=(), kind="NONE"), max_ticks=3)
        self.assertEqual([t.calls for t in ex.ticks], [1, 1, 1]); self.assertEqual(ex.stats["coverage_nudges"], 0)
        self.assertEqual({b["basis"]["label"] for b in rows(ex, "decision")}, {"NO_TRADE_ON_BRIEF_ONLY"})

    def test_available_but_unrequested_evidence_gets_one_neutral_follow_up_and_the_agent_may_decline_it(self):
        seen = []
        def agent(m, n):
            seen.append(m[-1]["content"])
            return decision("AAA: nothing", focus=("AAA",))                                 # never investigates, even when offered
        ex, _, _, _ = run(self.td, agent, max_ticks=2)
        self.assertEqual([t.calls for t in ex.ticks], [2, 2])                                 # exactly one follow-up per tick, never a loop
        fu = [x for x in seen if x.startswith("COVERAGE_FACTS")]
        self.assertEqual(len(fu), 2)
        for text in fu:
            self.assertIn("AAA", text); self.assertIn("not trading remains a valid decision", text)
            self.assertNotIn("buy", text.lower()); self.assertNotIn("enter", text.lower().replace("entry", ""))   # no suggestion about any conclusion
        self.assertEqual({b["basis"]["label"] for b in rows(ex, "decision")}, {"NO_TRADE_FOCUS_NOT_EXAMINED"})
        self.assertEqual(ex.stats["entries_accepted"], 0)                                     # declining the offer is not punished and not a trade

    def test_the_follow_up_is_answered_with_evidence_that_reaches_the_constructed_model_message(self):
        msgs = []
        def agent(m, n):
            msgs.append([x["content"] for x in m])
            last = m[-1]["content"]
            if last.startswith("COVERAGE_FACTS"):
                return CANDLES_AAA
            return decision("AAA read after looking") if last.startswith("RESULTS:") else decision("AAA nothing")
        ex, _, _, _ = run(self.td, agent, max_ticks=1)
        final = msgs[-1]
        self.assertTrue(final[-1].startswith("RESULTS:") and C.CANDLE_ID.findall(final[-1]))
        self.assertIn("COVERAGE_FACTS", " ".join(final))                                     # the offer is in the SAME conversation the evidence arrives in
        dec = rows(ex, "decision")[0]
        self.assertEqual((dec["basis"]["label"], dec["evidence_seen"] > 0, dec["basis"]["coverage_follow_up_offered"]), ("NO_TRADE_EVIDENCED", True, True))
        self.assertEqual(rows(ex, "tick")[0]["tool_requests"][0]["symbol"], "AAA")

    def test_genuinely_unavailable_evidence_is_not_chased_and_a_failed_answer_does_not_count_as_evidence(self):
        def agent(m, n):
            if m[-1]["content"].startswith("RESULTS:"):
                return decision("ZZZ is not in the universe and AAA weekly data is not available here; nothing more can be obtained", focus=("AAA",), kind="MISSING_EVIDENCE", missing=["weekly history"])
            return json.dumps({"requests": [{"tool": "market", "symbol": "ZZZ", "op": "candles", "frame": 15, "n": 4}, {"tool": "market", "symbol": "AAA", "op": "candles", "frame": 10080, "n": 400}]})
        ex, _, _, _ = run(self.td, agent, max_ticks=1)
        log = rows(ex, "tick")[0]["tool_requests"]
        self.assertFalse(log[0]["ok"])
        dec = rows(ex, "decision")[0]
        self.assertEqual(dec["basis"]["label"], "INVESTIGATION_PENDING")                         # the agent's own declared state is kept, not overwritten
        self.assertIn(ex.ticks[0].kind, ("decision",))

    def test_truly_incomplete_with_tool_rounds_exhausted_is_accepted_and_recorded_not_looped(self):
        cfg = ATIEConfig(); cfg.context.max_tool_rounds = 0
        ex, _, _, _ = run(self.td, lambda m, n: decision("cannot look: no rounds", focus=("AAA",), kind="MISSING_EVIDENCE", missing=["everything"]), cfg=cfg, max_ticks=2)
        self.assertEqual([t.calls for t in ex.ticks], [1, 1])
        self.assertEqual({b["basis"]["label"] for b in rows(ex, "decision")}, {"INVESTIGATION_PENDING"})

    def test_event_symbols_the_agent_ignored_are_measured_and_not_pressed(self):
        cov = INV.coverage({"summary": "s", "focus": []}, [], ["AAA", "BBB"])
        b = INV.decision_basis({"summary": "s", "focus": []}, cov, 0, False, False, delivered_event_symbols=["BBB"])
        self.assertEqual(b["delivered_event_symbols_not_named_or_examined"], ["BBB"]); self.assertEqual(b["label"], "NO_TRADE_ON_BRIEF_ONLY")

    def test_switching_the_follow_up_off_restores_the_previous_single_call_behaviour(self):
        cfg = ATIEConfig(); cfg.context.coverage_follow_up = False
        ex, _, _, _ = run(self.td, lambda m, n: decision("AAA nothing"), cfg=cfg, max_ticks=2)
        self.assertEqual([t.calls for t in ex.ticks], [1, 1])


class EntryRepair(Base):
    def _agent(self, data, first_override, repaired_override=None, resend_same=False):
        class Agent(A.EnterOnce):
            repair_seen = []
            def __call__(inner, m, n):
                last = m[-1]["content"]
                if last.startswith("ENTRY_NOT_ACCEPTABLE"):
                    Agent.repair_seen.append(last)
                    inner.evidence_override, inner.entered = (first_override if resend_same else repaired_override), False
                return super().__call__(m, n)
        return Agent(data, "AAA", 20, evidence_override=first_override, bad_unit=False), Agent

    def test_unshown_evidence_ids_are_repaired_once_with_the_exact_problem_and_no_price_is_touched(self):
        data = build(self.td)
        agent, K = self._agent(data, ["15m:2026-03-02T10:00"], None)
        ex, _, _, gate = run(self.td, agent, data=data, max_ticks=21)
        self.assertEqual((ex.stats["entry_repair_rounds"], ex.stats["entries_accepted"], ex.stats["entries_refused"]), (1, 1, 0))
        self.assertIn("evidence ids not shown to the model this tick", K.repair_seen[0]); self.assertIn("no price was touched", K.repair_seen[0])
        q = rows(ex, "entry_queued")[0]
        roles = [r["role"] for r in rows(ex, "model_reply")]
        self.assertEqual(roles, ["entry_as_first_written", "entry_after_repair_message"])
        first, second = [json.loads(r["raw"]) for r in rows(ex, "model_reply")]
        for k in ("entry", "stop", "target"):
            self.assertEqual(first["entries"][0][k], second["entries"][0][k], k)                    # the agent's own prices, identical, never adjusted by the host
        self.assertEqual((q["entry"], q["stop"], q["target"]), tuple(second["entries"][0][k] for k in ("entry", "stop", "target")))

    def test_repair_is_bounded_to_one_round_and_the_original_refusal_stands_if_the_agent_resends_the_same_entry(self):
        data = build(self.td)
        agent, K = self._agent(data, ["15m:2026-03-02T10:00"], None, resend_same=True)
        ex, _, _, _ = run(self.td, agent, data=data, max_ticks=21)
        self.assertEqual((ex.stats["entry_repair_rounds"], ex.stats["entries_accepted"], ex.stats["entries_refused"]), (1, 0, 1))
        self.assertIn("evidence ids not shown", json.dumps(rows(ex, "entry_refused")))
        self.assertEqual(len(K.repair_seen), 1)

    def test_what_the_helper_reports_is_exactly_what_the_legacy_path_refuses_with(self):
        data = build(self.td)
        cfg = ATIEConfig(); cfg.context.entry_repair_rounds = 0
        ex0, _, _, _ = run(self.td / "x" if (self.td / "x").mkdir() is None else self.td, A.EnterOnce(data, "AAA", 20, evidence_override=["15m:2026-03-02T10:00"], bad_unit=False), cfg=cfg, data=data, max_ticks=21)
        legacy = json.dumps(rows(ex0, "entry_refused"))
        agent, K = self._agent(data, ["15m:2026-03-02T10:00"], None)
        (self.td / "y").mkdir()
        ex1, _, _, _ = run(self.td / "y", agent, data=data, max_ticks=21)
        problem = json.loads(K.repair_seen[0].split("quoted exactly: ")[1].split(". Nothing was changed")[0])[0]
        self.assertIn(problem.replace("'", '\\"').split("[")[0].strip(), legacy)                      # same words as the refusal
        self.assertEqual((ex0.stats["entries_accepted"], ex1.stats["entries_accepted"]), (0, 1))

    def test_an_omitted_mandatory_rule_is_repairable_but_a_not_met_requirement_is_the_agents_own_finding(self):
        data = build(self.td)
        class Omit(A.EnterOnce):
            seen = []
            def __call__(inner, m, n):
                out = super().__call__(m, n)
                o = json.loads(out)
                if o.get("entries") and not m[-1]["content"].startswith("ENTRY_NOT_ACCEPTABLE"):
                    o["entries"][0]["rule_assessments"] = [a for a in o["entries"][0]["rule_assessments"] if a["rule_id"] != "method.stop"]
                if m[-1]["content"].startswith("ENTRY_NOT_ACCEPTABLE"):
                    Omit.seen.append(m[-1]["content"]); inner.entered = False
                return json.dumps(o)
        ex, _, _, _ = run(self.td, Omit(data, "AAA", 20, bad_unit=False), data=data, max_ticks=21)
        self.assertEqual(ex.stats["entry_repair_rounds"], 1); self.assertIn("mandatory", Omit.seen[0]); self.assertIn("method.stop", Omit.seen[0])
        (self.td / "z").mkdir()
        class NotMet(A.EnterOnce):
            def __call__(inner, m, n):
                o = json.loads(super().__call__(m, n))
                for e in o.get("entries") or []:
                    for a in e["rule_assessments"]:
                        if a["rule_id"] == "method.stop":
                            a["status"] = "NOT_MET"
                return json.dumps(o)
        ex2, _, _, _ = run(self.td / "z", NotMet(data, "AAA", 20, bad_unit=False), data=data, max_ticks=21)
        self.assertEqual((ex2.stats["entry_repair_rounds"], ex2.stats["entries_accepted"], ex2.stats["entries_refused"]), (0, 0, 1))      # no repair offered for the agent's own negative finding

    def test_price_and_risk_problems_are_never_repaired_and_the_target_is_never_moved(self):
        data = build(self.td)
        class LowR(A.EnterOnce):
            def __call__(inner, m, n):
                o = json.loads(super().__call__(m, n))
                for e in o.get("entries") or []:
                    e["target"] = round(e["entry"] + 1.2 * (e["entry"] - e["stop"]), 2)             # gross R 1.2 < 2.0
                return json.dumps(o)
        ex, _, _, _ = run(self.td, LowR(data, "AAA", 20, bad_unit=False), data=data, max_ticks=21)
        self.assertEqual((ex.stats["entry_repair_rounds"], ex.stats["entries_accepted"], ex.stats["rejected_min_gross_rr"]), (0, 0, 1))
        self.assertIn("target was not moved", json.dumps(rows(ex, "entry_refused")))

    def test_repair_off_switch_restores_immediate_refusal(self):
        data = build(self.td)
        cfg = ATIEConfig(); cfg.context.entry_repair_rounds = 0
        ex, _, _, _ = run(self.td, A.EnterOnce(data, "AAA", 20, evidence_override=["15m:2026-03-02T10:00"], bad_unit=False), cfg=cfg, data=data, max_ticks=21)
        self.assertEqual((ex.stats["entry_repair_rounds"], ex.stats["entries_refused"]), (0, 1))


class RawRepliesAndMeasurement(Base):
    def test_a_malformed_reply_is_preserved_whole_with_its_hash(self):
        import hashlib
        bad = '{"summary":"' + ("x" * 900) + '","summary":"dup"}'
        ex, _, _, _ = run(self.td, lambda m, n: bad, max_ticks=1)
        for r in rows(ex, "malformed_reply"):
            self.assertEqual(r["raw"], bad); self.assertEqual(r["raw_sha256"], hashlib.sha256(bad.encode()).hexdigest()); self.assertFalse(r["raw_truncated"])
        self.assertEqual(ex.ticks[0].kind, "abstain_malformed")                                  # still fail closed

    def test_the_repair_feedback_for_a_malformed_reply_still_quotes_the_exact_parser_error(self):
        sent = []
        def agent(m, n):
            sent.append(m[-1]["content"])
            return '{"summary":"a","summary":"b"}' if len(sent) == 1 else decision("ok", focus=())
        run(self.td, agent, max_ticks=1)
        self.assertTrue(sent[1].startswith("FORMAT_ERROR: unparseable reply"))

    def test_basis_counts_reach_the_performance_report(self):
        ex, _, _, _ = run(self.td, lambda m, n: decision("AAA nothing"), max_ticks=2)
        r = M.autonomy_intelligence(dict(ex.stats), ex.ticks, ex.citations, 0)
        self.assertEqual(r["investigation_basis"]["counts"], {"NO_TRADE_FOCUS_NOT_EXAMINED": 2}); self.assertEqual(r["investigation_basis"]["coverage_follow_ups"], 2)

    def test_no_future_information_in_any_message_the_model_is_given_including_the_new_follow_ups(self):
        msgs = []
        data = build(self.td)
        def agent(m, n):
            msgs.append((json.loads(m[1]["content"])["tick_et"], [x["content"] for x in m[1:]]))
            last = m[-1]["content"]
            if last.startswith("COVERAGE_FACTS"):
                return CANDLES_AAA
            return decision("AAA read") if last.startswith("RESULTS:") else decision("AAA nothing")
        ex, _, _, _ = run(self.td, agent, data=data, max_ticks=25)
        checked = 0
        for tick_et, conv in msgs:
            for text in conv:
                for cid in C.CANDLE_ID.findall(text):
                    if cid.startswith("15m:"):
                        self.assertLessEqual(cid[4:], tick_et[:16]); checked += 1
        self.assertGreater(checked, 20)


if __name__ == "__main__":
    unittest.main()
