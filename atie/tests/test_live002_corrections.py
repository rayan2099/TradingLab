"""Regression for the three production deficiencies demonstrated by ATIE-002A-LIVE-002 (owner approval 2026-12-13; docs/atie/ATIE_002A_LIVE_002_CORRECTION.md).

Synthetic fixtures and scripted replies only: no model, no network, no recorded market data. The exact 29,680-token halt and the META case are reproduced from the preserved records by
scripts/live002_review_reproduction.py and scripts/live002_recheck.py (those records are kept outside git)."""
import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from atie import context as X
from atie import investigation as INV
from atie.config import ATIEConfig
from atie.models import BudgetBreach, BudgetedModel, ScriptedModel
from atie.tests import agents as A
from atie.tests.test_atie import build, run as _run
from core.ai_decision_provider import estimate_tokens

CANDLES = lambda n=4: json.dumps({"requests": [{"tool": "market", "symbol": "AAA", "op": "candles", "frame": 15, "n": n}]})


def decision(summary="s", focus=("AAA",), kind="NONE", missing=(), **kw):
    return json.dumps({"summary": summary, "focus": list(focus), "uncertainty": {"kind": kind, "missing": list(missing)}, "notes_for_next_tick": "n", **kw})


def rows(ex, kind):
    return [r["payload"] for r in ex.journal.rows if r["kind"] == kind]


class Base(unittest.TestCase):
    def setUp(self):
        self._td = tempfile.TemporaryDirectory(); self.td = Path(self._td.name)
        self.data = build(self.td)
        self.n = 0

    def tearDown(self):
        self._td.cleanup()

    def go(self, script, limit=99999, max_ticks=1, rounds=None, data=None, lib=True):
        """Runs the real loop with the LOOP's input limit set to `limit` (the model wrapper itself never refuses here). Returns (examination, result, sent)."""
        self.n += 1
        d = self.td / f"r{self.n}"; d.mkdir()
        cfg = ATIEConfig(); cfg.context.max_input_tokens_per_call = limit
        cfg.context.closing_reserve_tokens = 0; cfg.context.investigation_reserve_tokens = 0          # these tests probe the hard limit itself
        if rounds is not None:
            cfg.context.max_tool_rounds = rounds
        stub = ScriptedModel(script)
        ex, res, _, _ = _run(d, stub, cfg=cfg, model=BudgetedModel(stub, input_bound=10 ** 7), max_ticks=max_ticks, data=data or self.data, lib=lib)
        return ex, res, stub.calls

    @staticmethod
    def est(messages):
        return estimate_tokens("\n".join(m["content"] for m in messages))

    def paths(self, ex):
        return [r["path"] for r in rows(ex, "context_bound")]

    def assert_no_run_halt(self, ex, res, calls, limit):
        self.assertIsNone(res["halt_reason"], res["halt_reason"])
        for c in calls:
            self.assertLessEqual(self.est(c), limit)                 # nothing over the limit was ever sent


class EveryAppendingPathNearItsLimit(Base):
    def test_investigate_now_is_not_appended_when_it_does_not_fit_and_the_decision_stands(self):
        s = lambda m, n: decision(kind="MISSING_EVIDENCE", missing=["a level"])
        _, _, calls = self.go(s)
        limit = self.est(calls[0])
        ex, res, calls = self.go(s, limit=limit)
        self.assert_no_run_halt(ex, res, calls, limit)
        self.assertEqual(self.paths(ex), ["investigate_now"]); self.assertEqual(len(calls), 1)
        d = rows(ex, "decision")[0]
        self.assertEqual(d["investigation"], {"complete": False, "reason": "follow-up not sent: context limit"})

    def test_coverage_follow_up_is_not_appended_when_it_does_not_fit(self):
        s = lambda m, n: decision()
        _, _, calls = self.go(s)
        limit = self.est(calls[0])
        ex, res, calls = self.go(s, limit=limit)
        self.assert_no_run_halt(ex, res, calls, limit)
        self.assertEqual(self.paths(ex), ["coverage_follow_up"]); self.assertEqual(ex.stats["coverage_nudges"], 0); self.assertEqual(len(rows(ex, "decision")), 1)

    def test_format_repair_that_does_not_fit_ends_only_that_review(self):
        s = lambda m, n: "not json " * 600 if n == 0 else decision(focus=())
        _, _, calls = self.go(s)
        limit = self.est(calls[0]) + 500                                          # room for later briefs, none for re-sending the long malformed reply
        ex, res, calls = self.go(s, limit=limit, max_ticks=3)
        self.assert_no_run_halt(ex, res, calls, limit)
        self.assertEqual(self.paths(ex), ["format_error"]); self.assertEqual([t.kind for t in ex.ticks], ["abstain_context", "decision", "decision"])

    def test_forced_decision_notice_that_does_not_fit_ends_only_that_review(self):
        s = lambda m, n: CANDLES() if not m[-1]["content"].startswith("RESULTS:") else decision()
        _, _, calls = self.go(s, rounds=0)
        limit = self.est(calls[1][:-1])                                          # everything up to the results fits, the notice does not
        ex, res, calls = self.go(s, limit=limit, rounds=0, max_ticks=2)
        self.assert_no_run_halt(ex, res, calls, limit)
        self.assertEqual(self.paths(ex)[0], "tool_rounds_exhausted"); self.assertEqual(len(ex.ticks), 2)

    def test_no_more_requests_notice_that_does_not_fit_ends_only_that_review(self):
        s = lambda m, n: CANDLES()                                               # keeps asking even when forced
        _, _, calls = self.go(s, rounds=0)
        limit = self.est(calls[1])
        ex, res, calls = self.go(s, limit=limit, rounds=0, max_ticks=2)
        self.assert_no_run_halt(ex, res, calls, limit)
        self.assertIn("no_more_requests", self.paths(ex)); self.assertEqual([t.kind for t in ex.ticks][0], "abstain_context"); self.assertEqual(len(ex.ticks), 2)

    def test_context_full_is_sent_when_it_fits_and_ends_the_review_when_it_does_not(self):
        s = lambda m, n: CANDLES(30) if n == 0 else decision(focus=())
        _, _, calls = self.go(s)
        base = self.est(calls[0])
        ex, res, calls = self.go(s, limit=base + 200)
        self.assert_no_run_halt(ex, res, calls, base + 200)
        self.assertTrue(calls[1][-1]["content"].startswith("CONTEXT_FULL")); self.assertEqual(ex.ticks[0].kind, "decision")
        ex, res, calls = self.go(s, limit=base, max_ticks=2)
        self.assert_no_run_halt(ex, res, calls, base)
        self.assertEqual(self.paths(ex)[0], "context_full"); self.assertEqual(ex.ticks[0].kind, "abstain_context"); self.assertEqual(len(ex.ticks), 2)

    def test_entry_repair_that_does_not_fit_is_skipped_and_the_original_refusal_stands(self):
        mk = lambda: A.EnterOnce(self.data, "AAA", 20, evidence_override=["15m:2026-03-02T10:00"], bad_unit=False)
        _, _, calls = self.go(mk(), max_ticks=20)
        entry_call = [c for c in calls if c[-1]["content"].startswith("RESULTS:")][0]
        limit = self.est(entry_call)
        ex, res, calls = self.go(mk(), limit=limit, max_ticks=22)
        self.assert_no_run_halt(ex, res, calls, limit)
        self.assertIn("entry_repair", self.paths(ex)); self.assertEqual((ex.stats["entry_repair_rounds"], ex.stats["entries_accepted"], ex.stats["entries_refused"]), (0, 0, 1))
        self.assertEqual(len(ex.ticks), 22)

    def test_a_brief_over_the_limit_makes_no_call_and_never_stops_the_run(self):
        ex, res, calls = self.go(lambda m, n: decision(), limit=100, max_ticks=3)
        self.assertEqual((len(calls), res["halt_reason"], [t.kind for t in ex.ticks]), (0, None, ["abstain_context"] * 3))

    def test_the_model_wrappers_own_input_refusal_is_local_but_spending_refusals_still_halt_the_run(self):
        class Refuses:
            name = "refuses"; input_bound = 10 ** 7

            def __init__(self, msg):
                self.msg, self.calls = msg, 0

            def complete(self, m, mx):
                self.calls += 1
                raise BudgetBreach(self.msg)
        for i, (msg, halts) in enumerate((("INPUT_BOUND_EXCEEDED_NO_CALL_MADE est=1 > 0", False), ("LEDGER_REFUSED_NO_CALL_MADE: cap", True),
                                          ("RESERVATION_UNDERESTIMATE_BREACH billed=2 reserved=1", True), ("BILLED_INPUT_ABOVE_AUTHORIZED_BOUND x", True))):
            d = self.td / f"b{i}"; d.mkdir()
            model = Refuses(msg)
            ex, res, _, _ = _run(d, None, cfg=ATIEConfig(), model=model, max_ticks=3, data=self.data)
            self.assertEqual((res["halt_reason"] is not None, model.calls), (halts, 1 if halts else 3), msg)


class PreservingTheLastValidDecision(Base):
    def test_a_review_that_cannot_finish_its_follow_up_keeps_the_decision_and_says_so(self):
        def s(m, n):
            return decision() if n == 0 else CANDLES(30)
        _, _, calls = self.go(s)
        limit = self.est(calls[1])                                                # the follow-up fits; the requested results and the CONTEXT_FULL notice do not
        ex, res, calls = self.go(s, limit=limit)
        self.assert_no_run_halt(ex, res, calls, limit)
        d = rows(ex, "decision")[0]
        self.assertEqual((d["summary"], d["investigation"]["complete"], ex.ticks[0].kind), ("s", False, "decision"))

    def test_a_held_entry_is_not_executed_when_the_agent_had_asked_for_more_evidence(self):
        data = self.data
        class AsksAgain(A.EnterOnce):
            def __call__(inner, m, n):
                if m[-1]["content"].startswith("ENTRY_NOT_ACCEPTABLE"):
                    return CANDLES(60)
                return super().__call__(m, n)
        mk = lambda: AsksAgain(data, "AAA", 20, evidence_override=["15m:2026-03-02T10:00"], bad_unit=False)
        _, _, calls = self.go(mk(), max_ticks=20)
        limit = self.est([c for c in calls if c[-1]["content"].startswith("ENTRY_NOT_ACCEPTABLE")][0])
        ex, res, calls = self.go(mk(), limit=limit, max_ticks=22)
        self.assert_no_run_halt(ex, res, calls, limit)
        self.assertEqual(len(rows(ex, "held_entry_not_executed")), 1); self.assertEqual((ex.stats["entries_proposed"], ex.stats["fills"]), (0, 0))


class Observations(unittest.TestCase):
    class D:
        symbols = ["AAA"]

        def frames_at(self, s, t):
            return {15: [{"t": 1_700_000_000_000, "end": 1_700_000_900_000, "o": 10.0, "h": 11.5, "l": 9.5, "c": 350.62, "v": 5.0, "et_date": "2023-11-14"}]}

    def candle(self, value):
        from core import perception as PERC
        cid = PERC.candle_id(self.D().frames_at("AAA", 0)[15][0], 15)
        o = {"symbol": "AAA", "frame": 15, "kind": "candle_value", "value": value, "status": "confirmed", "source": "tool", "candle": cid, "field": "c"}
        return X.check_observations([o], data=self.D(), cutoff_ms=0, universe=["AAA"], shown_events={})[0]

    def test_a_numeric_string_is_compared_as_a_number_and_the_original_is_kept(self):
        r = self.candle("350.62")
        self.assertEqual((r["verdict"], r["observation"]["value"], r["parsed_value"]), ("verified", "350.62", 350.62))
        self.assertEqual(self.candle(350.62)["verdict"], "verified")

    def test_a_genuinely_wrong_number_is_still_contradicted(self):
        self.assertEqual(self.candle("350.99")["verdict"], "contradicted"); self.assertEqual(self.candle(349.0)["verdict"], "contradicted")

    def test_what_is_not_one_number_is_malformed_not_contradicted(self):
        for bad in ("about 350", "350.62 or 351", "1,350.62", "o10 h11.5 c350.62", True, None, "nan", [350.62]):
            r = self.candle(bad)
            self.assertEqual((r["verdict"], r["effective_status"]), ("malformed", "unresolved"), repr(bad))

    def structure(self, value, host="ESTABLISHED_DOWN"):
        o = {"symbol": "AAA", "frame": 60, "kind": "structure_state", "value": value, "status": "confirmed", "source": "tool"}
        with mock.patch.object(X, "measure_structure", lambda d, s, t, f: host):
            return X.check_observations([o], data=None, cutoff_ms=0, universe=["AAA"], shown_events={})[0]

    def test_recorded_label_formats_are_read_by_their_label(self):
        for v in ("ESTABLISHED_DOWN", "ESTABLISHED_DOWN_LH_140.00_139.69_LL_137.89_126.54", "ESTABLISHED_DOWN (LH 139.69->132.46, LL 137.89->126.54), last close 130.24",
                  "established_down (LH 470.03→460.17, HL 446.13→450.52)"):
            r = self.structure(v)
            self.assertEqual((r["verdict"], r["parsed_value"], r["observation"]["value"]), ("verified", "ESTABLISHED_DOWN", v), v)

    def test_a_wrong_label_is_contradicted_and_ambiguous_prose_is_neither_verified_nor_contradicted(self):
        self.assertEqual(self.structure("ESTABLISHED_UP")["verdict"], "contradicted")
        self.assertEqual(self.structure("ESTABLISHED_UP (HH 12, HL 11)")["verdict"], "contradicted")
        for v in ("ESTABLISHED_DOWN but turning up", "ESTABLISHED_DOWN (no longer)", "ESTABLISHED_DOWN, ESTABLISHED_UP", "ESTABLISHED_DOWNISH", "UNDETERMINED or ESTABLISHED_DOWN"):
            self.assertIn(self.structure(v)["verdict"], ("unverifiable", "malformed"), v)
        self.assertEqual(self.structure("no swing highs above")["verdict"], "malformed")


class InvestigationDepth(Base):
    CLAIM = "No cited market level (swing high / seller area) at or above 683 on AAA to support the target"

    def test_an_unsearched_level_claim_is_stated_back_as_requested_frames_only(self):
        seen = []
        def s(m, n):
            seen.append(m[-1]["content"])
            if m[-1]["content"].startswith("RESULTS:"):
                return decision(summary="AAA stand aside: " + self.CLAIM)
            return CANDLES() if n == 0 else decision(summary="AAA stand aside: " + self.CLAIM)
        ex, res, calls = self.go(s)
        fu = [x for x in seen if x.startswith("COVERAGE_FACTS")][0]
        self.assertIn("level searches for AAA this review covered 15m and none on 60m, daily", fu)
        self.assertIn("not a suggestion about any conclusion", fu); self.assertNotIn("683", fu)             # states no price, promises nothing
        self.assertEqual(rows(ex, "decision")[0]["basis"]["label"], "NO_TRADE_LEVEL_CLAIM_NOT_SEARCHED")

    def test_a_missing_evidence_decision_gets_the_same_facts_in_its_one_follow_up(self):
        seen = []
        def s(m, n):
            seen.append(m[-1]["content"])
            return CANDLES() if n == 0 else decision(summary="x", kind="MISSING_EVIDENCE", missing=[self.CLAIM])
        self.go(s)
        fu = [x for x in seen if x.startswith("INVESTIGATE_NOW")]
        self.assertEqual(len(fu), 1); self.assertIn("none on 60m, daily", fu[0])

    def test_a_level_claim_backed_by_a_daily_search_is_not_followed_up(self):
        log = [{"tool": "market", "op": "pivots", "symbol": "AAA", "frame": 1440, "ok": True, "refused": None}]
        self.assertEqual(INV.level_claims({"summary": self.CLAIM}, log, ["AAA"]), [])

    def test_a_refused_or_non_level_daily_request_does_not_count_as_a_search(self):
        for entry in ({"tool": "market", "op": "pivots", "symbol": "AAA", "frame": 1440, "ok": False}, {"tool": "market", "op": "structure", "symbol": "AAA", "frame": 1440, "ok": True}):
            self.assertEqual(INV.level_claims({"summary": self.CLAIM}, [entry], ["AAA"])[0]["symbol"], "AAA")

    def test_text_without_a_level_claim_is_not_flagged(self):
        for text in ("AAA daily and 60m are ESTABLISHED_DOWN; standing aside", "No valid pattern on AAA at the current price", "AAA: nothing completed"):
            self.assertEqual(INV.level_claims({"summary": text, "focus": ["AAA"]}, [], ["AAA"]), [], text)


if __name__ == "__main__":
    unittest.main()
