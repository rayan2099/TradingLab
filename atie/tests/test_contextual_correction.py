"""Regression fixtures for the contextual-intelligence correction (owner 2026-12-12). They reproduce, offline, the failure modes recorded in ATIE-002A-LIVE-001 at calls 46, 94/95 and 98:
a 'universe scan' sentence that lumped NVDA with AMZN and GOOGL and carried NVDA's daily as ESTABLISHED_DOWN from memory (host measurement: ESTABLISHED_UP), an AMZN event attributed to NVDA,
claims about META and AAPL dailies that the host measured differently, a stale AMZN 60m claim, and MISSING_EVIDENCE declared with tool rounds left. No vendor prices are used: only labels from the record."""
import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from atie import context as X
from atie.tests.test_atie import build, run
from atie.tests.test_integration_monitor import cfg_with

# host measurements recorded for the failing ticks (D-116 labels from the replay of the real window; labels only)
HOST = {
    "call46": {("META", 1440): "UNDETERMINED", ("AAPL", 1440): "UNDETERMINED", ("META", 60): "ESTABLISHED_UP", ("AAPL", 60): "ESTABLISHED_DOWN"},
    "call95": {("NVDA", 60): "ESTABLISHED_DOWN", ("NVDA", 1440): "ESTABLISHED_UP", ("AMZN", 60): "ESTABLISHED_UP", ("AMZN", 1440): "ESTABLISHED_DOWN", ("AAPL", 1440): "CORRECTIVE_IN_UPTREND"},
    "call98": {("NVDA", 60): "ESTABLISHED_DOWN", ("NVDA", 1440): "ESTABLISHED_UP", ("AMZN", 60): "UNDETERMINED", ("AMZN", 1440): "ESTABLISHED_DOWN"},
}
UNIVERSE = ["AAPL", "MSFT", "NVDA", "AMZN", "META", "GOOGL"]


def obs(symbol, frame, value, status="confirmed", source="tool", ref=None, kind="structure_state", **kw):
    o = {"symbol": symbol, "frame": frame, "kind": kind, "value": value, "status": status, "source": source}
    if ref:
        o["source_ref"] = ref
    o.update(kw)
    return o


def patched(tick):
    return mock.patch.object(X, "measure_structure", lambda data, sym, cutoff, frame: HOST[tick].get((sym, frame)))


class RecordedFailures(unittest.TestCase):
    def test_call95_the_amzn_event_cannot_be_attributed_to_nvda(self):
        events = {"587f15cb41ec": "AMZN", "3a230ed8773e": "NVDA"}
        with patched("call95"):
            r = X.check_observations([obs("NVDA", 60, "ESTABLISHED_UP", source="event", ref="587f15cb41ec")], data=None, cutoff_ms=0, universe=UNIVERSE, shown_events=events)
        self.assertEqual(r[0]["verdict"], "rejected_cross_symbol_attribution")
        self.assertEqual(r[0]["effective_status"], "unresolved")
        self.assertIn("AMZN", r[0]["why"])

    def test_call95_the_amzn_claim_itself_is_verified_and_the_nvda_60m_claim_is_contradicted_by_measurement(self):
        events = {"587f15cb41ec": "AMZN"}
        with patched("call95"):
            r = X.check_observations([obs("AMZN", 60, "ESTABLISHED_UP", source="event", ref="587f15cb41ec"), obs("NVDA", 60, "ESTABLISHED_UP", source="tool")], data=None, cutoff_ms=0, universe=UNIVERSE, shown_events=events)
        self.assertEqual([x["verdict"] for x in r], ["verified", "contradicted"])
        self.assertEqual(r[1]["host_value"], "ESTABLISHED_DOWN")

    def test_calls94_95_98_nvdas_daily_carried_from_memory_is_a_hypothesis_and_contradicted(self):
        for tick in ("call95", "call98"):
            with patched(tick):
                r = X.check_observations([obs("NVDA", 1440, "ESTABLISHED_DOWN", source="memory")], data=None, cutoff_ms=0, universe=UNIVERSE, shown_events={})
            self.assertEqual(r[0]["verdict"], "contradicted")
            self.assertEqual(r[0]["host_value"], "ESTABLISHED_UP")
        with patched("call95"):
            conf = X.check_observations([obs("NVDA", 1440, "ESTABLISHED_DOWN", status="confirmed", source="memory")], data=None, cutoff_ms=0, universe=UNIVERSE, shown_events={})
        self.assertIn("note", conf[0])                                                   # downgraded because memory and inference cannot be confirmed

    def test_call46_claims_about_meta_and_aapl_dailies_are_contradicted(self):
        with patched("call46"):
            r = X.check_observations([obs("META", 1440, "ESTABLISHED_DOWN"), obs("AAPL", 1440, "ESTABLISHED_DOWN"), obs("AAPL", 60, "ESTABLISHED_DOWN")], data=None, cutoff_ms=0, universe=UNIVERSE, shown_events={})
        self.assertEqual([x["verdict"] for x in r], ["contradicted", "contradicted", "verified"])

    def test_call98_a_stale_amzn_60m_claim_is_shown_stale_when_restated(self):
        stored = [{"tick": "12-02T13:30", "symbol": "AMZN", "frame": 60, "kind": "structure_state", "value": "ESTABLISHED_UP", "declared_status": "confirmed", "effective_status": "confirmed", "verdict": "verified", "source": "event"}]
        with patched("call95"):
            self.assertTrue(X.restate_claims(stored, data=type("D", (), {"symbols": UNIVERSE})(), cutoff_ms=0)[0]["still_true"])
        with patched("call98"):
            row = X.restate_claims(stored, data=type("D", (), {"symbols": UNIVERSE})(), cutoff_ms=0)[0]
        self.assertFalse(row["still_true"]); self.assertEqual(row["host_value_now"], "UNDETERMINED")

    def test_unknown_event_unknown_symbol_and_malformed_observations_are_rejected_deterministically(self):
        with patched("call95"):
            r = X.check_observations([obs("NVDA", 60, "ESTABLISHED_UP", source="event", ref="not-delivered"), obs("ZZZZ", 60, "x"), {"symbol": "NVDA"}], data=None, cutoff_ms=0, universe=UNIVERSE, shown_events={"a": "NVDA"})
        self.assertEqual([x["verdict"] for x in r], ["rejected_unknown_event", "rejected_unknown_symbol", "malformed"])

    def test_numerical_candle_claims_are_checked_against_the_candle_not_the_model(self):
        class D:
            symbols = ["AAA"]
            def frames_at(self, s, t):
                return {15: [{"t": 1_700_000_000_000, "end": 1_700_000_900_000, "o": 10.0, "h": 11.5, "l": 9.5, "c": 11.0, "v": 5.0, "et_date": "2023-11-14"}]}
        from core import perception as PERC
        cid = PERC.candle_id(D().frames_at("AAA", 0)[15][0], 15)
        good = X.check_observations([obs("AAA", 15, 11.5, kind="candle_value", candle=cid, field="h")], data=D(), cutoff_ms=0, universe=["AAA"], shown_events={})
        bad = X.check_observations([obs("AAA", 15, 12.0, kind="candle_value", candle=cid, field="h")], data=D(), cutoff_ms=0, universe=["AAA"], shown_events={})
        gone = X.check_observations([obs("AAA", 15, 1, kind="candle_value", candle="15m:1999-01-01T10:00", field="h")], data=D(), cutoff_ms=0, universe=["AAA"], shown_events={})
        self.assertEqual((good[0]["verdict"], bad[0]["verdict"], gone[0]["verdict"]), ("verified", "contradicted", "rejected_candle_not_visible"))


class InTheLoop(unittest.TestCase):
    def setUp(self):
        self._td = tempfile.TemporaryDirectory(); self.td = Path(self._td.name)

    def tearDown(self):
        self._td.cleanup()

    def test_the_brief_carries_host_measured_structure_for_every_symbol_and_flags_flips(self):
        data = build(self.td)
        briefs = []
        flip = {"n": 0}
        def script(m, n):
            if not m[-1]["content"].startswith("RESULTS:"):
                briefs.append(json.loads(m[1]["content"]))
            return json.dumps({"summary": "x", "uncertainty": {"kind": "NONE"}, "notes_for_next_tick": "n"})
        def measure(d, s, t, f):
            return "ESTABLISHED_UP" if (len(briefs) < 3 or s != "BBB") else "ESTABLISHED_DOWN"
        with mock.patch.object(X, "measure_structure", measure):
            run(self.td, script, data=data, max_ticks=5)
        rows = briefs[0]["symbol_context"]["rows"]
        self.assertEqual(sorted(rows), sorted(data.symbols))
        self.assertTrue(all(set(("60m", "1d")) <= set(r) for r in rows.values()))
        flips = [b["symbol_context"]["rows"]["BBB"].get("changed_since_last_brief") for b in briefs]
        self.assertTrue(any(f for f in flips)); self.assertEqual(flips[0], None)

    def test_a_contradicted_confirmed_claim_comes_back_in_the_next_brief_and_memory_restates_it(self):
        data = build(self.td)
        seen = []
        def script(m, n):
            if not m[-1]["content"].startswith("RESULTS:"):
                seen.append(json.loads(m[1]["content"]))
            bad = obs("AAA", 1440, "ESTABLISHED_DOWN", source="tool")
            return json.dumps({"summary": "x", "uncertainty": {"kind": "NONE"}, "notes_for_next_tick": "n", "observations": [bad]})
        with mock.patch.object(X, "measure_structure", lambda d, s, t, f: "ESTABLISHED_UP"):
            ex, *_ = run(self.td, script, data=data, max_ticks=3)
        self.assertEqual(ex.stats["observations_contradicted_or_rejected"], 3)
        self.assertEqual(seen[0]["claims_contradicted_or_rejected_last_tick"], [])
        c = seen[1]["claims_contradicted_or_rejected_last_tick"]
        self.assertEqual((c[0]["verdict"], c[0]["host_value"]), ("contradicted", "ESTABLISHED_UP"))
        # the compact brief (2026-12-13) does not repeat in memory what the contradiction list of the same brief already shows with the host value
        self.assertEqual((c[0]["value"], seen[1]["memory_omissions"]["claims_superseded_or_already_listed"]), ("ESTABLISHED_DOWN", 1))
        dec = [r["payload"] for r in ex.journal.rows if r["kind"] == "decision"][0]
        self.assertEqual(dec["observations_checked"][0]["verdict"], "contradicted")

    def test_missing_evidence_with_rounds_left_triggers_one_investigation_nudge_and_never_a_loop(self):
        data = build(self.td)
        calls = []
        def script(m, n):
            calls.append(m[-1]["content"][:30])
            if m[-1]["content"].startswith("INVESTIGATE_NOW"):
                return json.dumps({"requests": [{"tool": "market", "symbol": "AAA", "op": "candles", "frame": 15, "n": 2}]})
            if m[-1]["content"].startswith("RESULTS:") and any(c.startswith("INVESTIGATE_NOW") for c in calls):
                return json.dumps({"summary": "done", "uncertainty": {"kind": "MISSING_EVIDENCE", "missing": ["still unknown"]}, "notes_for_next_tick": "n"})
            return json.dumps({"summary": "x", "uncertainty": {"kind": "MISSING_EVIDENCE", "missing": ["AAA daily structure"]}, "notes_for_next_tick": "n"})
        ex, *_ = run(self.td, script, data=data, max_ticks=2)
        self.assertEqual(ex.stats["investigation_nudges"], 2)                                      # once per tick
        self.assertEqual(sum(1 for c in calls if c.startswith("INVESTIGATE_NOW")), 2)

    def test_entry_citing_candle_ids_shown_only_for_another_symbol_is_rejected_as_cross_symbol(self):
        from atie.tests import agents as A
        from atie.tests.test_preflight import Base as PB
        data = build(self.td)
        class CrossAgent(A.EnterOnce):
            def __call__(s, m, n):
                out = s_super(s, m, n)
                o = json.loads(out)
                if o.get("requests"):
                    o["requests"][0]["symbol"] = "BBB"                                             # look at BBB only, then enter AAA citing what was shown for BBB
                    return json.dumps(o)
                return out
        s_super = A.EnterOnce.__call__
        ex, *_ = run(self.td, CrossAgent(data, "AAA", 20), data=data)
        ref = [r["payload"] for r in ex.journal.rows if r["kind"] == "entry_refused"]
        self.assertTrue(any("cross-symbol evidence attribution" in json.dumps(x["reasons"]) for x in ref), ref)
        self.assertEqual(ex.stats["rejected_cross_symbol_evidence"], 1)

    def test_an_entry_resting_on_a_contradicted_confirmed_claim_is_refused(self):
        from atie.tests import agents as A
        data = build(self.td)
        class ClaimAgent(A.EnterOnce):
            def __call__(s, m, n):
                out = A.EnterOnce.__call__(s, m, n)
                o = json.loads(out)
                if o.get("entries"):
                    cid = o["entries"][0]["pretrade"]["trigger"]["at"]                       # a FALSE FACT: a close that the candle did not have
                    o["observations"] = [{"symbol": "AAA", "frame": 15, "kind": "candle_value", "value": 1.0, "status": "confirmed", "source": "tool", "candle": cid, "field": "c"}]
                    return json.dumps(o)
                return out
        ex, *_ = run(self.td, ClaimAgent(data, "AAA", 20), data=data)
        ref = [r["payload"] for r in ex.journal.rows if r["kind"] == "entry_refused"]
        self.assertTrue(any("contradicts or that is mis-attributed" in json.dumps(x["reasons"]) for x in ref), ref)
        self.assertEqual(ex.stats["rejected_entry_on_contradicted_claim"], 1)

    def test_the_agent_remains_free_to_stand_aside_or_trade_nothing_is_forced(self):
        data = build(self.td)
        ex, *_ = run(self.td, lambda m, n: json.dumps({"summary": "x", "uncertainty": {"kind": "NONE"}, "notes_for_next_tick": "n"}), data=data, max_ticks=3)
        self.assertEqual(ex.stats["entries_accepted"], 0)
        self.assertEqual(ex.stats["fills"], 0)


if __name__ == "__main__":
    unittest.main()
