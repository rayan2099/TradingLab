import unittest
from pathlib import Path

from atie import monitor as M
from atie.replay import ReplayData

ROOT = Path.home() / "TradingLab_Data" / "alpaca_sip"


class Mon(unittest.TestCase):
    def mk(self):
        class D:
            symbols = []
            event_times = [1000 + i * 900_000 for i in range(40)]
        return M.Monitor(D(), queue_max=3, freshness_ms=3600_000)

    def ev(self, m, i, t):
        return m._event(f"S{i}", "volume_rank_1", f"c{i}", t, {"rank": 1}, {"op": "volume"})

    def test_dedupe_eviction_and_expiry_are_counted_as_missed(self):
        m = self.mk()
        for i in range(5):
            m._enqueue(self.ev(m, i, 1000 + i), 1000 + i)
        m._enqueue(self.ev(m, 4, 1004), 1005)                       # duplicate
        self.assertEqual(m.report()["duplicates_dropped"], 1)
        self.assertEqual(m.report()["missed_evicted_unseen"], 2)
        m.expire(1000 + 20 * 900_000)
        self.assertEqual(m.report()["missed_expired_unseen"], 3)

    def test_delivery_investigation_qualification_execution_are_separate(self):
        m = self.mk()
        e = self.ev(m, 1, 1000)
        m._enqueue(e, 1000)
        got = m.deliver(1000 + 900_000)
        self.assertEqual(got[0]["age_session_min"], 15)
        led = m.ledger[e["event_id"]]
        self.assertIsNone(led["first_investigated_ms"])
        m.mark_investigated(e["event_id"], 1000 + 10 * 900_000, "examined_after_delivery")
        self.assertEqual(led["latency_min"], 150)
        self.assertIsNone(led["qualified"]); self.assertIsNone(led["executed"])
        self.assertEqual(m.report()["symbol_examination_split"]["examined_in_the_call_that_delivered_the_event"], 1)

    def test_neutrality_guard(self):
        m = self.mk()
        M.assert_neutral(self.ev(m, 1, 0))
        bad = self.ev(m, 2, 0); bad["facts"]["entry"] = 1.0
        with self.assertRaises(ValueError):
            M.assert_neutral(bad)

    @unittest.skipUnless(ROOT.exists(), "vendor data not present")
    def test_real_data_outside_atie001_window_is_neutral_and_causal(self):
        d = ReplayData(ROOT, ["AAPL"])
        ts = [t for t in d.event_times if t >= 1766534400000][:140]       # from 2025-12-24 UTC, outside the ATIE-001 window
        m = M.Monitor(d)
        evs = []
        for t in ts:
            evs += m.observe(t)
        self.assertTrue(evs)
        for e in evs:
            M.assert_neutral(e)
            self.assertLessEqual(e["observed_at_ms"], max(ts))
            self.assertEqual(e["provenance"]["cutoff_ms"], e["observed_at_ms"])
        self.assertEqual(m.stats["read_errors"], 0)


if __name__ == "__main__":
    unittest.main()
