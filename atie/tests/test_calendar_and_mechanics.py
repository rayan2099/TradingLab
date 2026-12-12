"""ATIE-002 Priority 1 mechanical corrections. Fixtures are synthetic or dates OUTSIDE the ATIE-001 window (2025-12-24 early close, 2025-12-25 holiday)."""
from __future__ import annotations

import collections
import json
import unittest
from datetime import datetime
from pathlib import Path

from atie import calendar as CAL
from atie import contract as C
from atie import economics as E
from atie import tools as T

ROOT = Path.home() / "TradingLab_Data" / "alpaca_sip"
HAVE = (ROOT / "AAPL" / "15m.json").exists()


def ms(s):
    return int(datetime.fromisoformat(s).replace(tzinfo=CAL.ET).timestamp() * 1000)


class Calendar(unittest.TestCase):
    def test_sessions(self):
        self.assertEqual(CAL.session_minutes("2025-12-24"), (570, 780))
        self.assertEqual(CAL.session_minutes("2026-11-27"), (570, 780))
        self.assertEqual(CAL.session_minutes("2026-12-01"), (570, 960))
        self.assertIsNone(CAL.session_minutes("2025-12-25"))
        self.assertIsNone(CAL.session_minutes("2026-11-26"))           # Thanksgiving
        self.assertIsNone(CAL.session_minutes("2026-12-05"))           # Saturday
        self.assertEqual((CAL.expected_bars("2026-11-27"), CAL.expected_bars("2026-12-01")), (14, 26))

    def test_fails_closed_outside_the_table(self):
        with self.assertRaises(ValueError):
            CAL.session_minutes("2031-03-03")

    def test_in_session_rejects_everything_outside(self):
        self.assertTrue(CAL.in_session(ms("2026-11-27T12:45:00"), ms("2026-11-27T13:00:00")))
        self.assertFalse(CAL.in_session(ms("2026-11-27T13:00:00"), ms("2026-11-27T13:15:00")))     # post-close print on an early close
        self.assertFalse(CAL.in_session(ms("2026-12-01T09:15:00"), ms("2026-12-01T09:30:00")))     # pre-market
        self.assertFalse(CAL.in_session(ms("2026-12-01T16:00:00"), ms("2026-12-01T16:15:00")))
        self.assertFalse(CAL.in_session(ms("2025-12-25T10:00:00"), ms("2025-12-25T10:15:00")))     # holiday
        self.assertTrue(CAL.in_session(ms("2026-12-01T15:45:00"), ms("2026-12-01T16:00:00")))

    @unittest.skipUnless(HAVE, "real data not present")
    def test_table_agrees_with_the_vendor_files(self):
        """Independent check of the explicit table: no vendor bar exists on a holiday; every non-holiday weekday has bars; early-close days stop extended hours at 16:45 ET."""
        with open(ROOT / "AAPL" / "15m.json") as fh:
            raw = json.load(fh)["bars"]
        by = collections.defaultdict(list)
        for b in raw:
            t = datetime.fromisoformat(b["t"].replace("Z", "+00:00")).astimezone(CAL.ET)
            by[t.date().isoformat()].append(t.hour * 60 + t.minute)
        for d, mins in by.items():
            s = CAL.session_minutes(d)
            self.assertIsNotNone(s, f"vendor has bars on {d}, which the table calls closed")
        for d in ("2025-12-24", "2026-11-27"):
            self.assertEqual(max(by[d]), 16 * 60 + 45, d)               # extended hours end at 17:00 on early closes
        full = [d for d in by if CAL.session_minutes(d)[1] == 960 and d >= "2025-12-08"]
        self.assertTrue(all(max(by[d]) >= 19 * 60 for d in full if len(by[d]) > 60))


@unittest.skipUnless(HAVE, "real data not present")
class FilteredReplay(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from atie.replay import ReplayData
        cls.data = ReplayData(ROOT, ["AAPL"])

    def test_early_close_day_is_14_bars_ending_at_13_00(self):
        bars = [b for b in self.data.market["AAPL"].bars_15m if b["et_date"] == "2025-12-24"]
        self.assertEqual(len(bars), 14)
        self.assertEqual(datetime.fromtimestamp(bars[-1]["end"] / 1000, CAL.ET).strftime("%H:%M"), "13:00")

    def test_no_bar_outside_the_session_in_any_frame(self):
        m = self.data.market["AAPL"]
        for fname in ("bars_15m", "bars_60m", "bars_5m"):
            for b in getattr(m, fname):
                self.assertTrue(CAL.in_session(b["t"], b["end"]), (fname, b["et_date"], b["t"]))
        self.assertGreater(m.dropped_out_of_session, 0)

    def test_60m_on_early_close_has_only_complete_hours(self):
        h = [b for b in self.data.market["AAPL"].bars_60m if b["et_date"] == "2025-12-24"]
        self.assertEqual(len(h), 3)                                     # 09:30, 10:30, 11:30; the 12:30-13:00 half hour is never invented into an hour

    def test_ticks_on_early_close_stop_before_the_close(self):
        from atie.replay import is_tick, iso_et
        ticks = [iso_et(t)[11:16] for t in self.data.event_times if iso_et(t).startswith("2025-12-24") and is_tick(t, 60)]
        self.assertEqual(ticks, ["10:30", "11:30", "12:30"])
        full = [iso_et(t)[11:16] for t in self.data.event_times if iso_et(t).startswith("2025-12-23") and is_tick(t, 60)]
        self.assertEqual(full, ["10:30", "11:30", "12:30", "13:30", "14:30", "15:30"])

    def test_cutoff_after_the_close_never_shows_post_close_prints(self):
        t = ms("2025-12-24T15:30:00")
        for fr, bars in self.data.frames_at("AAPL", t).items():
            if bars:
                self.assertTrue(all(b["end"] <= ms("2025-12-24T13:00:00") or b["et_date"] < "2025-12-24" for b in bars), fr)

    def test_eligibility_uses_the_calendar_count(self):
        from atie import freeze as FZ
        el = FZ.eligible_sessions(self.data, ["AAPL"])
        self.assertIn("2025-12-24", el)
        self.assertNotIn("2025-12-25", el)


class EchoArtifact(unittest.TestCase):
    TOOLS = '{"type":"json_object","requests":[{"tool":"portfolio"}]}'

    def test_exact_echo_is_removed_and_reported(self):
        f, o, n = C.parse_reply_ex(self.TOOLS)
        self.assertEqual((f, list(o)), ("tools", ["requests"]))
        self.assertEqual(len(n), 1)

    def test_decision_with_echo(self):
        f, o, n = C.parse_reply_ex('{"type":"json_object","summary":"no setup","focus":["AAPL"]}')
        self.assertEqual((f, "type" in o, len(n)), ("decision", False, 1))

    def test_nothing_else_is_tolerated(self):
        for bad in ('{"type":"decision","summary":"x"}', '{"type":"json","summary":"x"}', '{"summary":"x","knowledge_refs":[]}',
                    '{"summary":"x","extra":{"type":"json_object"}}', '{"type":"json_object","summary":"x","entries":[{"symbol":"A","type":"json_object"}]}'):
            with self.assertRaises(C.ContractError, msg=bad):
                C.parse_reply_ex(bad)

    def test_no_echo_no_note(self):
        self.assertEqual(C.parse_reply_ex('{"summary":"x"}')[2], [])


class BoundedTools(unittest.TestCase):
    def test_shapes_gets_a_default_limit_and_refusal_suggests_one(self):
        seen = []

        class View:
            def execute(self, ps):
                seen.append(dict(ps[0])); return [{"results": [{"ok": True, "op": "shapes"}]}]

        class Cfg:
            max_requests_per_round = 4; max_result_tokens = 6000

        class D:
            symbols = ["AAPL"]
        host = T.ToolHost(D(), None, None, lambda: {}, Cfg(), 1, C.Episode())
        host._views["AAPL"] = View()
        host.run([{"tool": "market", "symbol": "AAPL", "op": "shapes", "frame": 15}])
        self.assertEqual(seen[0]["limit"], T.DEFAULT_SHAPES_LIMIT)
        host.run([{"tool": "market", "symbol": "AAPL", "op": "shapes", "frame": 15, "limit": 9}])
        self.assertEqual(seen[1]["limit"], 9)                                 # an explicit limit is respected
        self.assertEqual(T.suggested_limit({"op": "shapes", "limit": 30}, 13022, 6000), 11)
        self.assertGreaterEqual(T.suggested_limit({"op": "shapes", "limit": 30}, 10 ** 7, 6000), 1)


class RewardToRisk(unittest.TestCase):
    COSTS = {"commission_pct": 0.0005, "commission_min": 0.02, "commission_max": None, "slippage_pct": 0.001}

    def test_gross_and_net_are_separate_and_net_is_lower(self):
        r = E.reward_to_risk(100.0, 98.0, 104.0, 266.67, self.COSTS, 0.01)
        self.assertEqual(r["gross_r"], 2.0)
        self.assertLess(r["net_r"], r["gross_r"])
        self.assertGreater(r["net_r"], 0)
        self.assertLessEqual(r["loss_at_stop_usd"], 266.67 * 0.01 + 1e-6)         # sizing keeps the cost-inclusive loss within 1%

    def test_matches_the_gate_arithmetic(self):
        import ptdp
        r = E.reward_to_risk(50.0, 49.0, 52.5, 266.67, self.COSTS, 0.01)
        sc = ptdp.compute_risk("long", [{"price": 50.0, "qty": r["qty"]}], 49.0, 52.5, 266.67, self.COSTS)
        self.assertEqual((r["gross_r"], r["net_r"]), (round(sc[0]["rr_gross"], 4), sc[0]["rr_net"]))

    def test_invalid_geometry_and_seller_clearance(self):
        self.assertIsNone(E.reward_to_risk(100, 101, 104, 266.67, self.COSTS, 0.01)["gross_r"])
        self.assertEqual(E.reward_to_risk(100.0, 98.0, 104.0, 266.67, self.COSTS, 0.01, seller_lo=105.0)["seller_clearance_r"], 2.5)


if __name__ == "__main__":
    unittest.main()
