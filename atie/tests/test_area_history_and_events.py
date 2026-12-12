import unittest

from atie.area_history import area_history
from core.perception import candle_id
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

ET = ZoneInfo("America/New_York")


def bar(i, o, h, l, c, v=100):
    t = datetime(2026, 3, 2, 9, 30, tzinfo=ET) + timedelta(days=i)
    ms = int(t.timestamp() * 1000)
    return {"t": ms, "end": ms + 86_400_000, "o": o, "h": h, "l": l, "c": c, "v": v, "et_date": t.date().isoformat()}


class History(unittest.TestCase):
    def setUp(self):
        # origin: a bearish candle 100 -> 96, range 95..101; then a close above, a return into the range, a close below
        self.bars = [bar(0, 98, 99, 97, 98), bar(1, 100, 101, 95, 96), bar(2, 97, 104, 96, 103), bar(3, 103, 105, 102, 104), bar(4, 104, 104.5, 100.5, 102),
                     bar(5, 102, 103, 99, 100), bar(6, 100, 100.5, 93, 94), bar(7, 94, 95, 92, 93)]
        self.o = candle_id(self.bars[1], 1440)

    def test_chronology_is_ordered_factual_and_has_no_verdict(self):
        r = area_history(self.bars, 1440, self.o)
        self.assertEqual(r["origin_candle"]["direction"], "down_close")
        self.assertEqual(r["departure"], {"first_close_outside_range": candle_id(self.bars[2], 1440), "direction": "above"})
        kinds = [(row["candle"], row["facts"]) for row in r["chronology"]]
        self.assertEqual(kinds[0][1], ["close_above_range"])
        self.assertIn("range_reentered_after_close_above", kinds[1][1] + kinds[2][1])
        self.assertTrue(any("close_moved_inside_to_below" in f for _, fs in kinds for f in fs))
        from atie.monitor import assert_neutral
        assert_neutral({k: v for k, v in r.items() if k != "note"})            # no trade-shaped key anywhere in the data

    def test_unknown_origin_is_refused(self):
        with self.assertRaises(ValueError):
            area_history(self.bars, 1440, "1d:1999-01-01")

    def test_paging(self):
        r = area_history(self.bars, 1440, self.o, offset=1, limit=1)
        self.assertEqual(len(r["chronology"]), 1)
        self.assertGreaterEqual(r["chronology_rows_total"], 3)


if __name__ == "__main__":
    unittest.main()
