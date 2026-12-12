"""Calendar correction verified along the whole data path, with a synthetic vendor file that behaves like the real one: extended hours every day, post-close
prints after an early close (here with absurd highs and tiny volume so any leak is visible), a bar on an exchange holiday. Dates are outside the ATIE-001 window:
2026-11-26 is a holiday and 2026-11-27 closes at 13:00 in the exchange table, but the series here is synthetic."""
import json
import re
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

from atie import calendar as CAL
from atie import monitor as M
from atie.replay import ReplayData, can_decide, is_tick, iso_et
from atie.tests import agents as A
from atie.tests.test_atie import run
from core.market_tools import MarketView, OPS
from core.perception import observe

ET = ZoneInfo("America/New_York")
EARLY = "2026-11-27"
HOLIDAY = "2026-11-26"
POST_CLOSE_JUNK_HIGH = 9999.0
LATE_ID = re.compile(r"(15m|5m|60m):2026-11-27T(1[3-9]|2\d):\d\d")


def iso(dt):
    return dt.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def make(root: Path, symbol: str, seed_price: float = 100.0):
    import random
    rng = random.Random(len(symbol) + 7)
    price, bars, daily = seed_price, [], []
    d = datetime(2026, 10, 12).date()
    while d <= datetime(2026, 12, 4).date():
        if d.weekday() >= 5:
            d += timedelta(days=1); continue
        ds = d.isoformat()
        close_min = 13 * 60 if ds == EARLY else 16 * 60
        t = datetime(d.year, d.month, d.day, 4, 0, tzinfo=ET)
        end_ext = 16 * 60 + 45 if ds == EARLY else 19 * 60 + 45
        hi = lo = vs = None
        o_day = None
        while t.hour * 60 + t.minute <= end_ext:
            m = t.hour * 60 + t.minute
            regular = 9 * 60 + 30 <= m < close_min
            o = price
            c = o * (1 + rng.gauss(0, 0.002))
            h, l = max(o, c) * 1.001, min(o, c) * 0.999
            v = 10000 + rng.randrange(5000) if regular else 50
            if ds == EARLY and m >= close_min:
                h = POST_CLOSE_JUNK_HIGH                                  # post-close print with an absurd high: a leak would be unmissable
            if ds != HOLIDAY or True:
                bars.append({"t": iso(t), "o": round(o, 4), "h": round(h, 4), "l": round(l, 4), "c": round(c, 4), "v": v})
            if regular:
                o_day = o if o_day is None else o_day
                hi = h if hi is None else max(hi, h); lo = l if lo is None else min(lo, l); vs = (vs or 0) + v
            price = c
            t += timedelta(minutes=15)
        if ds != HOLIDAY and hi is not None:
            daily.append({"t": iso(datetime(d.year, d.month, d.day, 9, 30, tzinfo=ET)), "o": round(o_day, 4), "h": round(hi, 4), "l": round(lo, 4), "c": round(price, 4), "v": vs})
        d += timedelta(days=1)
    p = root / symbol
    p.mkdir(parents=True, exist_ok=True)
    (p / "15m.json").write_text(json.dumps({"bars": bars}))
    (p / "daily.json").write_text(json.dumps({"bars": daily}))


class DataPath(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls._td = tempfile.TemporaryDirectory(); cls.td = Path(cls._td.name)
        for s in ("AAA", "BBB"):
            make(cls.td / "data", s)
        cls.data = ReplayData(cls.td / "data", ["AAA", "BBB"])

    @classmethod
    def tearDownClass(cls):
        cls._td.cleanup()

    def day_ends(self, sym, ds):
        return [e for e in self.data.ends[sym] if iso_et(e)[:10] == ds]

    def test_historical_15m_has_no_post_close_bar_and_no_holiday_bar(self):
        for s in ("AAA", "BBB"):
            ends = self.day_ends(s, EARLY)
            self.assertEqual(len(ends), 14)
            self.assertEqual(iso_et(max(ends))[11:16], "13:00")
            self.assertEqual(self.day_ends(s, HOLIDAY), [])
            self.assertTrue(all(b["h"] < POST_CLOSE_JUNK_HIGH for b in self.data.bars15[s]))

    def test_60m_is_built_only_from_in_session_bars(self):
        m = self.data.market["AAA"]
        early = [b for b in m.bars_60m if b["et_date"] == EARLY]
        self.assertEqual([iso_et(b["t"])[11:16] for b in early], ["09:30", "10:30", "11:30"])     # the 12:30-13:00 half hour has no 60m candle (V1 needs 4 bars per bucket)
        self.assertTrue(all(b["h"] < POST_CLOSE_JUNK_HIGH for b in m.bars_60m))
        fifteen = {b["t"]: b for b in m.bars_15m}
        for b in early:
            parts = [fifteen[b["t"] + k * 900_000] for k in range(4)]
            self.assertAlmostEqual(b["v"], sum(x["v"] for x in parts))

    def test_daily_and_weekly_never_show_the_day_before_it_is_over(self):
        t_mid = next(e for e in self.data.ends["AAA"] if iso_et(e).startswith(EARLY + "T12:30"))
        fr = self.data.frames_at("AAA", t_mid)
        self.assertTrue(all(iso_et(b["t"])[:10] < EARLY for b in fr[1440]))                    # the day's own daily bar becomes visible at 16:00, after every decision that day
        self.assertTrue(all(b["h"] < POST_CLOSE_JUNK_HIGH for b in fr[1440]))
        v = MarketView(fr, "AAA", t_mid)
        wk = v.execute([{"op": "candles", "frame": 10080, "n": 3}])[0]["results"][0]
        self.assertNotIn("2026-11-27", json.dumps(wk))

    def test_no_op_and_no_perception_section_names_a_post_close_candle(self):
        for ds, hhmm in ((EARLY, "12:30"), (EARLY, "12:45"), ("2026-11-30", "10:00"), ("2026-12-01", "15:45")):
            t = next(e for e in self.data.ends["AAA"] if iso_et(e).startswith(f"{ds}T{hhmm}"))
            fr = self.data.frames_at("AAA", t)
            v = MarketView(fr, "AAA", t)
            blobs = []
            for op, spec in OPS.items():
                params = {"op": op}
                if op in ("candles", "structure", "pivots", "areas", "gaps", "volume", "nearby", "shapes", "patterns", "swings", "candle_history", "breaks", "sma", "rsi", "fib", "divergence_inputs"):
                    params["frame"] = 15
                if op == "breaks": params["level"] = 100.0
                if op in ("sma", "rsi", "divergence_inputs"): params["period"] = 14
                try:
                    blobs.append(json.dumps(v.execute([params])[0]["results"][0], ensure_ascii=False))
                except Exception:
                    pass
            blobs.append(json.dumps(observe(fr, "AAA", t), ensure_ascii=False))
            text = "\n".join(blobs)
            self.assertFalse(LATE_ID.search(text), f"{ds} {hhmm}: {LATE_ID.search(text).group(0) if LATE_ID.search(text) else ''}")
            self.assertNotIn(str(POST_CLOSE_JUNK_HIGH), text)

    def test_events_are_generated_only_on_in_session_bars_and_cite_no_post_close_candle(self):
        mon = M.Monitor(self.data, queue_max=2000)
        evs = []
        for t in self.data.event_times:
            if iso_et(t)[:10] >= "2026-11-24":
                evs += mon.observe(t)
        self.assertTrue(evs)
        for e in evs:
            self.assertFalse(LATE_ID.search(json.dumps(e)))
            self.assertLessEqual(e["observed_at_ms"], max(self.data.event_times))
        self.assertEqual(mon.report()["coverage"]["share"], 1.0)

    def test_decision_scheduling_on_the_early_close_day(self):
        ticks = [iso_et(e)[11:16] for e in self.day_ends("AAA", EARLY) if is_tick(e, 60)]
        self.assertEqual(ticks, ["10:30", "11:30", "12:30"])
        can = [iso_et(e)[11:16] for e in self.day_ends("AAA", EARLY) if can_decide(e)]
        self.assertEqual(can[-1], "12:45")                                                      # the 13:00 bar end is the close: no decision, nothing could fill after it

    def test_paper_execution_and_every_model_request_across_the_early_close(self):
        all_ticks = [e for e in self.data.event_times if is_tick(e, 60)]
        pick = next(i for i, e in enumerate(all_ticks) if iso_et(e).startswith(EARLY + "T12:30")) + 1
        seen = []

        class Spy(A.EnterOnce):
            def __call__(s, messages, n):
                seen.append(json.dumps(messages, ensure_ascii=False))
                return super().__call__(messages, n)
        ex, res, data, _ = run(self.td / "run", Spy(self.data, "AAA", pick), data=self.data)
        self.assertEqual(res["ticks"], len(all_ticks))
        for blob in seen:
            self.assertFalse(LATE_ID.search(blob))
            self.assertNotIn(str(POST_CLOSE_JUNK_HIGH), blob)
        fills = [r["payload"] for r in ex.journal.rows if r["kind"] == "fill"]
        for f in fills:
            self.assertFalse(f["bar_open_et"].startswith(EARLY) and f["bar_open_et"][11:16] >= "13:00")
        for r in ex.journal.rows:
            if r["kind"] in ("decision", "tick"):
                tk = r["payload"].get("tick", "")
                self.assertFalse(tk.startswith(EARLY) and tk[11:16] >= "13:00", tk)

    def test_calendar_table_agrees_with_the_synthetic_vendor_shape(self):
        self.assertEqual(CAL.expected_bars(EARLY), 14)
        self.assertEqual(CAL.expected_bars("2026-11-30"), 26)
        self.assertIsNone(CAL.session_minutes(HOLIDAY))


if __name__ == "__main__":
    unittest.main()
