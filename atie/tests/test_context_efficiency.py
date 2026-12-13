"""Context efficiency correction (owner 2026-12-13; docs/atie/CONTEXT_EFFICIENCY_CORRECTION.md). Synthetic fixtures and scripted replies only: no model, no network, no recorded market data."""
import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from atie import brief_memory as BM
from atie import context as X
from atie.config import ATIEConfig
from atie.models import BudgetedModel, ScriptedModel
from atie.tests.test_atie import build, run as _run
from core.ai_decision_provider import estimate_tokens

UNI = ["AAA", "BBB", "CCC"]


class D:
    symbols = UNI


def dec(tick, notes="", summary="", claims=(), unc=None, inv=None, focus=()):
    d = {"tick": tick, "notes": notes, "summary": summary, "focus": list(focus), "observations_checked": list(claims), "uncertainty": unc}
    if inv:
        d["investigation"] = inv
    return d


def claim(sym, value, frame=60, verdict="verified"):
    return {"symbol": sym, "frame": frame, "kind": "structure_state", "value": value, "verdict": verdict}


def view(decisions, host=lambda d, s, t, f: "ESTABLISHED_UP", reported=None):
    with mock.patch.object(X, "measure_structure", host):
        return BM.memory_view(decisions, data=D(), cutoff_ms=0, already_reported=reported)


class Memory(unittest.TestCase):
    def test_newest_statement_about_every_symbol_stays_verbatim_and_the_rest_is_named_not_rewritten(self):
        ds = [dec("t1", notes="CCC watch 12.50 only here", summary="old CCC and AAA story"), dec("t2", notes="AAA again, older", summary="AAA older summary"),
              dec("t3", notes="AAA trigger 101.25", summary="AAA newest")]
        rows, om = view(ds)
        self.assertEqual((rows[-1]["notes"], rows[-1]["summary"]), ("AAA trigger 101.25", "AAA newest"))
        self.assertEqual(rows[0]["notes"], "CCC watch 12.50 only here")                  # the only newest statement about CCC
        self.assertEqual((rows[1].get("notes"), rows[1]["omitted"]), (None, ["notes", "summary"]))
        kept = {v for r in rows for k, v in r.items() if k in ("notes", "summary")}
        self.assertTrue(kept <= {d[k] for d in ds for k in ("notes", "summary")})       # every shown text is an original, whole
        self.assertIn("journal", BM.MEMORY_NOTE)

    def test_claims_are_listed_only_when_no_longer_true_and_counted_otherwise(self):
        ds = [dec("t1", claims=[claim("AAA", "ESTABLISHED_DOWN"), claim("BBB", "ESTABLISHED_UP")]), dec("t2", claims=[claim("CCC", "ESTABLISHED_UP"), claim("BBB", "ESTABLISHED_UP", 15)])]
        rows, om = view(ds, host=lambda d, s, t, f: "ESTABLISHED_UP")
        stale = [c for r in rows for c in r.get(BM.CLAIMS_KEY, [])]
        self.assertEqual([(c["symbol"], c["value"], c["host_value_now"], c["still_true"]) for c in stale], [("AAA", "ESTABLISHED_DOWN", "ESTABLISHED_UP", False)])
        self.assertEqual((om["claims_equal_to_symbol_context"], om["claims_the_host_cannot_check"]), (2, 1))

    def test_unresolved_investigations_survive_even_when_their_text_is_omitted(self):
        ds = [dec("t1", notes="BBB x", unc={"kind": "MISSING_EVIDENCE", "missing": ["BBB daily level"]}), dec("t2", notes="BBB y", inv={"complete": False, "reason": "context limit"}, focus=["CCC"]), dec("t3", notes="BBB z")]
        rows, _ = view(ds)
        self.assertEqual(rows[0]["unresolved"]["missing"], ["BBB daily level"]); self.assertIn("notes", rows[0]["omitted"])
        self.assertEqual(rows[1]["unresolved"]["investigation_incomplete"], "context limit")

    def test_reserve_drops_whole_optional_items_only_and_never_the_newest_or_unresolved(self):
        ds = [dec("t1", notes="CCC n1", summary="s1 CCC", unc={"kind": "MISSING_EVIDENCE", "missing": ["CCC"]}), dec("t2", notes="BBB n2", claims=[claim("BBB", "ESTABLISHED_DOWN")]), dec("t3", notes="AAA n3", summary="AAA s3")]
        rows, _ = view(ds)
        n = 0
        while BM.drop_for_reserve(rows, n):
            n += 1
        self.assertGreater(n, 0)
        self.assertEqual((rows[-1]["notes"], rows[-1]["summary"]), ("AAA n3", "AAA s3"))
        self.assertIn("unresolved", rows[0])
        for r in rows[:-1]:
            self.assertFalse({"notes", "summary", BM.CLAIMS_KEY} & set(r)); self.assertTrue(r["omitted"])


class Events(unittest.TestCase):
    def test_events_are_factored_without_losing_anything(self):
        def ev(i, frame=60, cut=900, rule="methodology_v12.mother_sequence (swept_low = the mother low was broken; the fakey shape is yours to judge)"):
            return {"event_id": f"e{i}", "symbol": "AAA", "kind": "mother_sequence_completed_swept_low", "candle": "60m:2026-03-02T09:30", "state": "actionable",
                    "facts": {"frame": frame, "mother_high": 10.5 + i, "rule_applied": rule}, "provenance": {"op": {"tool": "core.perception", "frame": frame}, "cutoff_ms": cut}}
        batch = [ev(1), ev(2, cut=800), ev(3, frame=15), ev(4, rule="DIFFERENT"), {"event_id": "e5", "symbol": "BBB", "kind": "volume_rank_1", "facts": {"frame": 60, "v": 1.0}}]
        out, legend = BM.compact_events(batch, 900)
        self.assertEqual(BM.expand_events(out, legend, 900), batch)
        self.assertEqual([e["event_id"] for e in out], [e["event_id"] for e in batch])
        self.assertLess(len(json.dumps([out, legend])), len(json.dumps(batch)))


class InTheLoop(unittest.TestCase):
    def setUp(self):
        self._td = tempfile.TemporaryDirectory(); self.td = Path(self._td.name)
        self.data = build(self.td)
        self.n = 0

    def tearDown(self):
        self._td.cleanup()

    def go(self, script, max_ticks=1, **context):
        self.n += 1
        d = self.td / f"r{self.n}"; d.mkdir()
        cfg = ATIEConfig()
        for k, v in context.items():
            setattr(cfg.context, k, v)
        stub = ScriptedModel(script)
        ex, res, _, _ = _run(d, stub, cfg=cfg, model=BudgetedModel(stub), max_ticks=max_ticks, data=self.data)
        return ex, res, stub.calls

    def test_the_compact_brief_is_smaller_and_the_journal_returns_the_originals_exactly(self):
        long = "AAA " + "the same observation restated. " * 80
        def s(m, n):
            last = m[-1]["content"]
            brief = json.loads(m[1]["content"])
            if last.startswith("RESULTS:"):
                got.append(json.loads(last[len("RESULTS:"):]))
            elif len(brief["memory"]) == 4:
                return json.dumps({"requests": [{"tool": "journal", "op": "get", "tick": brief["memory"][0]["tick"], "fields": ["summary", "notes"]}]})
            return json.dumps({"summary": long, "focus": [], "uncertainty": {"kind": "NONE"}, "notes_for_next_tick": long})
        sizes = {}
        for compact in (True, False):
            got = []
            ex, res, calls = self.go(s, max_ticks=5, compact_brief=compact)
            sizes[compact] = max(estimate_tokens(c[1]["content"]) for c in calls)
            if compact:
                entry = got[0][0]["result"]["entries"][0]
                self.assertEqual((entry["summary"], entry["notes"]), (long, long))
                self.assertEqual(sorted(entry), ["notes", "summary", "tick"])
                last = json.loads(calls[-1][1]["content"])
                self.assertEqual(last["memory"][-1]["summary"], long)
                self.assertTrue(all(r["omitted"] == ["notes", "summary"] for r in last["memory"][:-1]))
        self.assertLess(sizes[True], sizes[False] * 0.5)

    def test_the_context_budget_is_journaled_and_the_reserve_leaves_named_items_out(self):
        long = lambda sym: sym + " " + "word " * 600
        def s(m, n):
            sym = ["AAA", "BBB"][n % 2]
            return json.dumps({"summary": long(sym), "focus": [], "uncertainty": {"kind": "NONE"}, "notes_for_next_tick": long(sym)})
        ex, res, calls = self.go(s, max_ticks=4, investigation_reserve_tokens=29000 - 3000)
        rec = [r["payload"] for r in ex.journal.rows if r["kind"] == "context_budget"]
        self.assertEqual(len(rec), 4)
        self.assertGreater(rec[-1]["items_left_out_for_reserve"], 0); self.assertIsNone(res["halt_reason"])
        last = json.loads(calls[-1][1]["content"])
        self.assertIn("summary", last["memory"][-1])
        self.assertTrue(any("omitted" in r for r in last["memory"][:-1]))

    def test_tool_results_may_not_use_the_capacity_kept_for_verification_until_the_follow_up_is_used(self):
        req = json.dumps({"requests": [{"tool": "market", "symbol": "AAA", "op": "candles", "frame": 15, "n": 30}]})
        def s(m, n):
            return req if n == 0 else json.dumps({"summary": "x", "focus": [], "uncertainty": {"kind": "NONE"}})
        _, _, calls = self.go(s)
        with_results = estimate_tokens("\n".join(x["content"] for x in calls[1]))
        ex, res, calls = self.go(s, closing_reserve_tokens=31000 // 1.1 - with_results + 500)
        self.assertTrue(calls[1][-1]["content"].startswith("CONTEXT_FULL"))
        self.assertIn("kept for checking your decision", calls[1][-1]["content"]); self.assertIn("about", calls[1][-1]["content"])
        ex, res, calls = self.go(s, closing_reserve_tokens=31000 // 1.1 - with_results + 500, coverage_follow_up=False)
        self.assertTrue(calls[1][-1]["content"].startswith("RESULTS:"))             # nothing is held back when there is no follow-up to keep it for

    def test_the_rules_answer_keeps_every_rule_and_says_once_how_to_search_his_words(self):
        seen = []
        def s(m, n):
            if m[-1]["content"].startswith("RESULTS:"):
                seen.append(json.loads(m[-1]["content"][len("RESULTS:"):])[0]["result"])
                return json.dumps({"summary": "x", "focus": []})
            return json.dumps({"requests": [{"tool": "rules"}]})
        self.go(s)
        self.assertEqual(seen[0]["search_his_words_with"]["op"], "search")
        choices = seen[0]["choose_one_buy_zone"] + seen[0]["choose_one_bullish_pattern"]
        self.assertTrue(all("search_his_words_with" not in r and r["rule_id"] and r["must_show"] and r["teacher_units"] for r in choices))
        self.assertTrue(all(r["rule_id"] and r["question"] for r in seen[0]["always_assessed_or_disqualifying"]))


if __name__ == "__main__":
    unittest.main()
