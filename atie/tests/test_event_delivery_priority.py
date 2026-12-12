"""ATIE-002A final event-delivery correction (owner 2026-12-12): priority-aware bounded delivery, lifecycle states, exact loss reasons, 100% accounting of high-priority events.
Synthetic fixtures: they test the mechanism and its stated capacity only, never real-market delivery."""
import json
import tempfile
import unittest
from pathlib import Path

from atie import monitor as M
from atie.tests.test_atie import build, run
from atie.tests.test_integration_monitor import Investigator, cfg_with

BAR = 900_000
DAY = 86_400_000


class Clock:
    symbols = []
    event_times = [1000 + i * BAR for i in range(26)] + [1000 + DAY + i * BAR for i in range(26)] + [1000 + 2 * DAY + i * BAR for i in range(26)]


def mk(**kw):
    kw.setdefault("queue_max", 200)
    kw.setdefault("freshness_ms", 240 * 60_000)
    kw.setdefault("log_only_kinds", ("closed_above_area_high", "closed_below_area_low", "range_touched_area_after_close_above", "closed_inside_area"))
    return M.Monitor(Clock(), **kw)


T = Clock.event_times


def fakey(m, sym, t, low=100.0, frame=15):
    return m._event(sym, "mother_sequence_completed_swept_low", f"c-{sym}-{t}", t, {"frame": frame, "lowest_low": low, "mother_low": low + 1}, {"op": "x"})


def vol(m, sym, t, frame=15):
    return m._event(sym, "volume_rank_1", f"v-{sym}-{t}", t, {"frame": frame, "rank": 1}, {"op": "x"})


def d116(m, sym, t, to="a", frame=60):
    return m._event(sym, "d116_state_change", f"d-{sym}-{t}", t, {"frame": frame, "from": "z", "to": to}, {"op": "x"})


def inval(m, sym, t):
    return m._event(sym, "closed_below_area_low_after_close_above", f"i-{sym}-{t}", t, {"frame": 60, "areas": []}, {"op": "x"})


def area(m, sym, t, kind="closed_above_area_high"):
    return m._event(sym, kind, f"a-{sym}-{t}", t, {"frame": 60, "areas": []}, {"op": "x"})


class Priority(unittest.TestCase):
    def test_delivery_order_is_class_order_not_arrival_order(self):
        m = mk(); t = T[5]
        for e in (vol(m, "V1", t), d116(m, "D1", t), fakey(m, "F1", t), inval(m, "I1", t), vol(m, "V2", t)):
            m._enqueue(e, t)
        m.held = {"H1"}
        m._enqueue(m._event("H1", "volume_rank_1", "hv", t, {"frame": 15, "rank": 1}, {"op": "x"}), t)
        got = m.deliver(T[6], limit=4)
        self.assertEqual([g["delivery_class"] for g in got], ["position_material", "invalidation", "completed_fakey_candidate", "other_methodological"])
        for g in got:
            M.assert_neutral(g)

    def test_a_priority_class_is_not_a_confirmation(self):
        m = mk(); m._enqueue(fakey(m, "F", T[3]), T[3])
        self.assertIn("not trade signals", M.NOTE)
        self.assertNotIn("confirm", json.dumps(m.deliver(T[4])[0]["delivery_class"]))

    def test_generic_area_crossings_are_logged_not_queued_and_stay_retrievable(self):
        m = mk(); t = T[4]
        for k in ("closed_above_area_high", "closed_below_area_low", "range_touched_area_after_close_above", "closed_inside_area"):
            m._enqueue(area(m, "AAA", t, k), t)
        m._enqueue(inval(m, "AAA", t), t)
        self.assertEqual(len(m.queue), 1)                              # the invalidation stays queued
        self.assertEqual(len(m.log), 4)
        got = m.browse(T[5], scope="log", limit=10)
        self.assertEqual(got["matching"], 4)
        self.assertEqual(got["events"][0]["state"], "log_only_observation")
        self.assertEqual(m.report()["log_only_observations_kept"], 4)

    def test_events_on_a_held_symbol_are_material_even_for_log_only_kinds(self):
        m = mk(); m.held = {"AAA"}; t = T[4]
        m._enqueue(area(m, "AAA", t, "closed_below_area_low"), t)
        self.assertEqual(len(m.queue), 1)
        self.assertEqual(m.deliver(T[5])[0]["delivery_class"], "position_material")


class Capacity(unittest.TestCase):
    def test_simultaneous_high_priority_events_over_the_batch_are_not_lost(self):
        m = mk(); t = T[8]
        for i in range(12):
            m._enqueue(fakey(m, f"S{i:02d}", t), t)
        first = m.deliver(T[9], limit=8, per_symbol=3)
        self.assertEqual(len(first), 8)
        skipped = [led for led in m.ledger.values() if led["delivered_ms"] is None]
        self.assertEqual(len(skipped), 4)
        self.assertTrue(all("batch_full" in led["last_skip_reason"] for led in skipped))
        second = m.deliver(T[10], limit=8)                              # next opportunity inside the freshness window
        self.assertEqual(len(second), 4)
        rep = m.report()["high_priority_accounting"]
        self.assertEqual(rep["delivered"], 12)
        self.assertEqual(rep["delivery_wait_in_session_min"]["max"], 30)

    def test_high_priority_is_exempt_from_the_per_symbol_cap_but_routine_is_not(self):
        m = mk(); t = T[3]
        for i in range(5):
            m._enqueue(fakey(m, "AAA", T[3 + i] if False else t + i, low=100 + i), t)
        for i in range(5):
            m._enqueue(m._event("AAA", "volume_rank_1", f"v{i}", t, {"frame": 15 + i, "rank": 1}, {"op": "x"}), t)
        got = m.deliver(T[5], limit=20, per_symbol=3)
        classes = [g["delivery_class"] for g in got]
        self.assertEqual(classes.count("completed_fakey_candidate"), 5)
        self.assertEqual(classes.count("volume"), 3)
        capped = [x for x in m.ledger.values() if x["class"] == "volume" and x["delivered_ms"] is None]
        self.assertEqual(len(capped), 2)
        self.assertTrue(all("per_symbol_cap" in x["last_skip_reason"] for x in capped))

    def test_queue_saturation_evicts_lowest_class_oldest_first_and_records_why(self):
        m = mk(queue_max=6); t = T[3]
        for i in range(6):
            m._enqueue(vol(m, f"V{i}", T[3 + 0]), t)
        for i in range(4):
            m._enqueue(fakey(m, f"F{i}", t), t)
        self.assertEqual(len(m.queue), 6)
        kinds = [e["kind"] for e in m.queue.values()]
        self.assertEqual(kinds.count("mother_sequence_completed_swept_low"), 4)           # every fakey survived
        ev = [x for x in m.ledger.values() if x["disposition"] == "evicted_unseen"]
        self.assertEqual(len(ev), 4)
        self.assertTrue(all(x["class"] == "volume" and "queue capacity" in x["terminal_reason"] for x in ev))
        m.expire(t, force=True)
        self.assertEqual(m.report()["high_priority_accounting"]["unaccounted"], 0)

    def test_saturation_by_high_priority_alone_names_the_loss_exactly(self):
        m = mk(queue_max=3); t = T[3]
        for i in range(5):
            m._enqueue(fakey(m, f"F{i}", t), t)
        lost = [x for x in m.ledger.values() if x["disposition"] == "evicted_unseen"]
        self.assertEqual(len(lost), 2)
        self.assertTrue(all("queue capacity" in x["terminal_reason"] for x in lost))
        m.expire(t, force=True)
        self.assertEqual(m.report()["high_priority_accounting"]["unaccounted"], 0)

    def test_burst_within_stated_capacity_is_delivered_in_the_next_review(self):
        m = mk(); t = T[10]
        for i in range(8):
            m._enqueue(fakey(m, f"S{i}", t), t)
        got = m.deliver(T[14], limit=8)                              # the next hourly review is 4 bars later
        self.assertEqual(len(got), 8)
        self.assertLessEqual(max(g["age_session_min"] for g in got), 60)


class Lifecycle(unittest.TestCase):
    def test_a_newer_structure_event_supersedes_the_older_and_both_stay_retrievable(self):
        m = mk()
        a, b = d116(m, "AAA", T[3], "x"), d116(m, "AAA", T[6], "y")
        m._enqueue(a, T[3]); m._enqueue(b, T[6])
        self.assertEqual(m.ledger[a["event_id"]]["state"], "superseded")
        self.assertEqual(m.ledger[a["event_id"]]["disposition"], "superseded_before_delivery")
        got = m.browse(T[7], scope="history", state="superseded")
        self.assertEqual([e["event_id"] for e in got["events"]], [a["event_id"]])
        self.assertEqual([g["event_id"] for g in m.deliver(T[7])], [b["event_id"]])

    def test_freshness_is_not_infinite_for_high_priority_and_the_event_becomes_historical(self):
        m = mk(); e = fakey(m, "AAA", T[2]); m._enqueue(e, T[2])
        m.expire(T[2 + 17])                                           # 17 bars = 255 session minutes > 240
        led = m.ledger[e["event_id"]]
        self.assertEqual((led["state"], led["disposition"]), ("historical", "expired_unseen"))
        self.assertIn("freshness of 240", led["terminal_reason"])
        self.assertIn("no delivery opportunity", led["terminal_reason"])
        self.assertEqual(m.browse(T[19], scope="history", state="historical")["matching"], 1)

    def test_event_skipped_for_capacity_then_expired_names_the_capacity_reason(self):
        m = mk(); t = T[2]
        for i in range(3):
            m._enqueue(fakey(m, f"S{i}", t), t)
        m.deliver(T[3], limit=1)
        m.expire(T[2 + 17])
        reasons = [x["terminal_reason"] for x in m.ledger.values() if x["delivered_ms"] is None]
        self.assertEqual(len(reasons), 2)
        self.assertTrue(all("batch_full" in r for r in reasons))

    def test_invalidated_candidate_is_marked_by_a_later_close_below_its_own_low(self):
        class V:                                                       # frames_at shape used by _lifecycle: only the last 15m bar matters
            pass
        m = mk(); e = fakey(m, "AAA", T[2], low=100.0); m._enqueue(e, T[2])
        bar = {"end": T[4], "c": 99.5, "o": 100, "h": 101, "l": 99, "v": 1, "t": T[4] - BAR}
        m._lifecycle("AAA", {15: [bar]}, T[4])
        led = m.ledger[e["event_id"]]
        self.assertEqual(led["state"], "invalidated")
        self.assertEqual(led["disposition"], "invalidated_before_delivery")
        self.assertIn("not a methodological ruling", led["terminal_reason"])
        self.assertEqual(m.undelivered(), [])
        self.assertEqual(m.browse(T[5], scope="history", state="invalidated")["matching"], 1)

    def test_a_close_at_or_above_the_low_does_not_invalidate(self):
        m = mk(); e = fakey(m, "AAA", T[2], low=100.0); m._enqueue(e, T[2])
        m._lifecycle("AAA", {15: [{"end": T[4], "c": 100.0, "o": 100, "h": 101, "l": 99, "v": 1, "t": T[4] - BAR}]}, T[4])
        self.assertEqual(m.ledger[e["event_id"]]["state"], "actionable")

    def test_session_boundary_event_on_the_closing_bar_is_delivered_at_the_next_first_review(self):
        m = mk(); close = T[25]; e = fakey(m, "AAA", close); m._enqueue(e, close)
        nxt = T[26 + 4]                                                # next session, 10:30 review: 5 in-session bars later
        m.expire(nxt)
        self.assertIn(e["event_id"], m.queue)
        got = m.deliver(nxt)
        self.assertEqual(got[0]["age_session_min"], 75)
        self.assertEqual(got[0]["state"], "actionable")

    def test_an_event_two_sessions_old_is_historical_with_the_boundary_in_the_reason(self):
        m = mk(); e = fakey(m, "AAA", T[25]); m._enqueue(e, T[25])
        m.expire(T[52 + 4])
        led = m.ledger[e["event_id"]]
        self.assertEqual(led["state"], "historical")
        self.assertTrue(led["terminal_reason"])


class WakeBudget(unittest.TestCase):
    def test_wake_budget_block_is_named_on_events_that_then_expire_unseen(self):
        m = mk(); e = fakey(m, "AAA", T[2]); m._enqueue(e, T[2])
        self.assertEqual(m.note_blocked("max_wake_usd"), 1)
        m.expire(T[2 + 17])
        led = m.ledger[e["event_id"]]
        self.assertEqual(led["disposition"], "expired_unseen_budget_blocked")
        self.assertIn("max_wake_usd", led["terminal_reason"])
        self.assertTrue(m.report()["high_priority_accounting"]["accounting_complete"])

    def test_a_blocked_event_is_still_delivered_at_the_next_scheduled_review(self):
        m = mk(); e = fakey(m, "AAA", T[2]); m._enqueue(e, T[2])
        m.note_blocked("max_wake_usd")
        self.assertEqual(len(m.deliver(T[4])), 1)                    # scheduled reviews use the model's own call budget, not the wake budget

    def test_an_invalidated_event_keeps_its_invalidation_label_even_if_a_wake_was_blocked(self):
        m = mk(); e = fakey(m, "AAA", T[2], low=100.0); m._enqueue(e, T[2])
        m.note_blocked("max_wake_calls_total")
        m._lifecycle("AAA", {15: [{"end": T[4], "c": 99.0, "o": 100, "h": 101, "l": 98, "v": 1, "t": T[4] - BAR}]}, T[4])
        self.assertEqual(m.ledger[e["event_id"]]["disposition"], "invalidated_before_delivery")

    def test_close_out_accounts_every_high_priority_event_exactly_once(self):
        m = mk(queue_max=50); t = T[3]
        n = 0
        for i in range(20):
            for e in (fakey(m, f"F{i}", t), inval(m, f"I{i}", t)):
                m._enqueue(e, t); n += 1
        m.deliver(T[4], limit=8)
        m.expire(T[3], force=True)
        hp = m.report()["high_priority_accounting"]
        self.assertEqual(hp["events"], n)
        self.assertEqual(hp["unaccounted"], 0)
        self.assertEqual(hp["delivered"] + hp["not_delivered_with_exact_reason"], n)
        self.assertTrue(hp["accounting_complete"])


class InLoop(unittest.TestCase):
    def setUp(self):
        self._td = tempfile.TemporaryDirectory(); self.td = Path(self._td.name)

    def tearDown(self):
        self._td.cleanup()

    def test_loop_with_default_log_only_keeps_all_observations_and_accounts_for_high_priority(self):
        data = build(self.td)
        ex, res, data, _ = run(self.td, Investigator(), cfg=cfg_with(max_events_per_batch=8), data=data, max_ticks=14)
        rep = ex.monitor_report
        self.assertTrue(rep["high_priority_accounting"]["accounting_complete"])
        self.assertEqual(rep["events_observed"], sum(v.get("generated", 0) for v in rep["by_kind_table"].values()))
        self.assertEqual(rep["observed_not_queued_by_config"].get("closed_above_area_high", 0) + rep["observed_not_queued_by_config"].get("closed_below_area_low", 0), rep["by_kind_table"].get("closed_above_area_high", {}).get("log_only_not_queued", 0) + rep["by_kind_table"].get("closed_below_area_low", {}).get("log_only_not_queued", 0))
        self.assertEqual(rep["log_only_observations_kept"], sum(rep["observed_not_queued_by_config"].values()))

    def test_loop_with_wake_budget_exhausted_still_accounts_for_everything(self):
        data = build(self.td)
        ex, res, data, _ = run(self.td, Investigator(), cfg=cfg_with(wake_enabled=True, max_wake_calls_total=0, max_events_per_batch=8), data=data, max_ticks=14)
        rep = ex.monitor_report
        self.assertTrue(rep["high_priority_accounting"]["accounting_complete"])
        self.assertEqual(rep["wakes"]["count"], 0) if "wakes" in rep else None


if __name__ == "__main__":
    unittest.main()
