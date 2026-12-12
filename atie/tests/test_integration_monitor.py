"""Offline end-to-end checks of the event-driven loop with scripted fixtures (no model, no paid call). Synthetic bars: plumbing evidence only."""
import json
import tempfile
import unittest
from pathlib import Path

from atie import monitor as M
from atie.config import ATIEConfig
from atie.replay import iso_et
from atie.tests.test_atie import build, run


class Investigator:
    """Reads only the messages. Looks at the symbol of the first event in the brief (one market request), then decides to do nothing."""

    def __init__(self):
        self.requests = []         # every user-visible request, as the model got it
        self.briefs = []

    def __call__(self, messages, n):
        self.requests.append(json.loads(json.dumps(messages)))
        brief = json.loads(messages[1]["content"])
        last = messages[-1]["content"]
        if not last.startswith("RESULTS:"):
            self.briefs.append(brief)
            evs = (brief.get("events") or {}).get("batch") or []
            if evs and "RESULTS:" not in last:
                return json.dumps({"requests": [{"tool": "market", "symbol": evs[0]["symbol"], "op": "candles", "frame": 15, "n": 2}]})
        return json.dumps({"summary": "looked", "focus": [], "uncertainty": {"kind": "NONE"}, "notes_for_next_tick": "n"})


def cfg_with(**kw):
    c = ATIEConfig()
    c.monitor.enabled = True
    for k, v in kw.items():
        setattr(c.monitor, k, v)
    return c


class Base(unittest.TestCase):
    def setUp(self):
        self._td = tempfile.TemporaryDirectory(); self.td = Path(self._td.name)

    def tearDown(self):
        self._td.cleanup()

    def go(self, **kw):
        ag = Investigator()
        data = build(self.td)
        ex, res, data, _ = run(self.td, ag, cfg=cfg_with(**kw), data=data, max_ticks=14)
        return ex, res, ag, data


class MonitorInLoop(Base):
    def test_every_symbol_is_observed_at_every_completed_bar(self):
        ex, res, ag, data = self.go()
        rep = ex.monitor_report
        self.assertEqual(rep["coverage"]["symbol_bars_observed"], rep["coverage"]["symbol_bars_expected"])
        self.assertEqual(rep["coverage"]["share"], 1.0)
        self.assertEqual(rep["read_errors"], 0)

    def test_events_reach_the_model_request_and_are_neutral(self):
        ex, res, ag, data = self.go()
        shown = [e for b in ag.briefs for e in (b.get("events") or {}).get("batch", [])]
        self.assertTrue(shown)
        for e in shown:
            M.assert_neutral(e)
            self.assertIn("age_min", e)
        self.assertTrue(all(b["kind"] == "scheduled_review" for b in ag.briefs))
        self.assertIn("not trade signals", ag.briefs[0]["events"]["note"])

    def test_wakes_are_off_unless_enabled(self):
        ex, res, ag, data = self.go()
        self.assertEqual(ex.stats["wakes"], 0)

    def test_wakes_between_ticks_are_bounded_batched_and_spaced(self):
        ex, res, ag, data = self.go(wake_enabled=True, min_wake_gap_minutes=45, max_wakes_per_day=2, max_events_per_batch=4, wake_tool_rounds=1)
        self.assertGreater(ex.stats["wakes"], 0, "scenario should produce at least one wake")
        wake_rows = [r["payload"] for r in ex.journal.rows if r["kind"] == "wake"]
        per_day = {}
        for w in wake_rows:
            per_day[w["tick"][:10]] = per_day.get(w["tick"][:10], 0) + 1
            self.assertLessEqual(len(w["events_delivered"]), 4)
            self.assertLessEqual(w["calls"], 1 + 2)                       # wake_tool_rounds + decision (+ one repair at most)
        self.assertTrue(all(n <= 2 for n in per_day.values()), per_day)
        wake_briefs = [b for b in ag.briefs if b["kind"] == "event_wake"]
        self.assertTrue(wake_briefs and all(b["events"]["batch"] for b in wake_briefs))
        # a wake never lands on a scheduled tick bar, never at or after the session close
        from atie.replay import can_decide, is_tick
        by_iso = {iso_et(t): t for t in data.event_times}
        for w in wake_rows:
            t = by_iso[w["tick"]]
            self.assertFalse(is_tick(t, 60))
            self.assertTrue(can_decide(t))

    def test_call_limit_blocks_wakes_and_the_blocked_events_are_recorded(self):
        ex, res, ag, data = self.go(wake_enabled=True, max_wake_calls_total=3, min_wake_gap_minutes=15, max_wakes_per_day=50)
        rep = ex.monitor_report
        self.assertLessEqual(rep["wakes"]["calls"], 3)
        self.assertGreater(rep["blocked_by_budget_or_limit"], 0)
        self.assertTrue(any(r["kind"] == "wake_skipped" for r in ex.journal.rows))

    def test_every_event_ends_in_exactly_one_recorded_disposition(self):
        ex, res, ag, data = self.go(wake_enabled=True, queue_max=10, freshness_minutes=60)
        rep = ex.monitor_report
        disp = rep["dispositions_at_report"]
        self.assertEqual(sum(disp.values()), rep["unique_events"])
        self.assertNotIn("queued", disp)
        self.assertGreater(rep["missed_evicted_unseen"] + rep["missed_expired_unseen"] + rep["missed_expired_budget_blocked"], 0)

    def test_discovery_is_split_and_latency_is_recorded(self):
        ex, res, ag, data = self.go(wake_enabled=True)
        rep = ex.monitor_report
        self.assertGreater(rep["investigated"], 0)
        self.assertEqual(set(rep["discovery_split"]) <= {"event_assisted", "agent_initiated"}, True)
        self.assertIsNotNone(rep["investigation_latency_min"]["median"])
        self.assertEqual(rep["qualified"], 0)                              # the scripted agent never proposes an entry
        self.assertEqual(rep["executed"], 0)


class Puller:
    def __init__(self):
        self.pulled = []

    def __call__(self, messages, n):
        brief = json.loads(messages[1]["content"])
        last = messages[-1]["content"]
        if last.startswith("RESULTS:"):
            for it in json.loads(last[8:]):
                if it["request"].get("tool") == "events":
                    self.pulled.append(it["result"])
            return json.dumps({"summary": "pulled", "focus": [], "uncertainty": {"kind": "NONE"}, "notes_for_next_tick": "n"})
        return json.dumps({"requests": [{"tool": "events", "limit": 5}, {"tool": "events", "kind": "volume_rank_1", "limit": 99}]})


class PullEvents(Base):
    def test_agent_can_pull_events_the_batch_could_not_show(self):
        ag = Puller()
        data = build(self.td)
        ex, res, data, _ = run(self.td, ag, cfg=cfg_with(max_events_per_batch=2), data=data, max_ticks=6)
        ok = [p for p in ag.pulled if p.get("ok")]
        self.assertTrue(ok)
        self.assertLessEqual(max(len(p["events"]) for p in ok), 5)
        for p in ok:
            for e in p["events"]:
                M.assert_neutral(e)
        refused = [p for p in ag.pulled if not p.get("ok")]
        self.assertTrue(refused)                                           # limit 99 is refused, nothing silently cut
        self.assertGreater(ex.monitor_report["delivered"], 2 * 6 // 2)


class EventKinds(Base):
    def test_every_documented_kind_can_be_produced_and_stays_neutral(self):
        data = build(self.td)
        mon = M.Monitor(data, queue_max=5000)
        evs = []
        for t in data.event_times:
            evs += mon.observe(t, {"AAA": {"zone_lo": 10 ** 6, "pattern_low": 10 ** 6}})
        kinds = {e["kind"] for e in evs}
        for k in ("held_close_below_stated_reference", "d116_state_change", "closed_above_area_high", "closed_below_area_low", "range_touched_area_after_close_above", "volume_rank_1"):
            self.assertIn(k, kinds, k)
        self.assertTrue(any(k.startswith("mother_sequence_completed") for k in kinds))
        w = next(e for e in evs if e["kind"] == "held_close_below_stated_reference")
        self.assertIn("agent itself stated", w["facts"]["source"])
        for e in evs:
            M.assert_neutral(e)
        self.assertEqual(mon.stats["read_errors"], 0)


class RiskLimitsUntouched(Base):
    def test_limits_in_the_brief_are_the_approved_ones(self):
        ex, res, ag, data = self.go(wake_enabled=True)
        lim = ag.briefs[0]["portfolio"]["limits"]
        self.assertEqual((lim["risk_per_trade"], lim["hard_drawdown"], lim["max_stop_pct"], lim["max_open_positions"]), (0.01, 0.05, 0.03, 3))
        self.assertEqual(ex.cfg.portfolio.min_gross_rr, 2.0)


if __name__ == "__main__":
    unittest.main()
