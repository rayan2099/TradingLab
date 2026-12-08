"""Offline tests for the D-131/D-132 downloader: guards, resume, point-in-time screen. No network."""
import json
import sys
import tempfile
import unittest
from datetime import date, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import acquire_volume_study as A  # noqa: E402

try:
    import pyarrow  # noqa: F401
except ImportError:
    pyarrow = None

PLENTY = 50 * 1000 ** 3
BAR = {"o": 1.0, "h": 2.0, "l": 0.5, "c": 1.5, "v": 10, "n": 2, "vw": 1.2}


def fake(calls):
    def fetch(path, params):
        calls.append(params)
        times = ("2021-03-15T13:25:00Z", "2021-03-15T13:30:00Z", "2021-03-15T19:55:00Z", "2021-03-15T20:00:00Z", "2021-03-15T20:05:00Z")
        return {"bars": {s: [dict(BAR, t=t) for t in times] for s in params["symbols"].split(",")}}
    return fetch


def units(*symbols):
    return [("2021", s, [s], "2021-01-01", "2021-12-31") for s in symbols]


class Guards(unittest.TestCase):
    def test_refuses_below_disk_floor_before_any_request(self):
        calls = []
        with tempfile.TemporaryDirectory() as d, self.assertRaises(A.DiskFloor):
            A.acquire("daily", units("AAA"), out=d, fetch=fake(calls), free=2 * 1000 ** 3)
        self.assertEqual(calls, [])

    def test_refuses_dates_outside_authorization(self):
        for start, end in (("2020-05-31", "2020-12-31"), ("2024-01-01", "2024-01-31"), ("2023-01-01", "2024-01-02")):
            with self.assertRaises(ValueError):
                A.bars(["AAA"], "1Day", start, end, fetch=fake([]))

    def test_intraday_keeps_closing_auction_bar_not_premarket(self):
        rows = A.bars(["AAA"], "5Min", "2021-01-01", "2021-12-31", fetch=fake([]))
        self.assertEqual([r["t"][11:16] for r in rows], ["13:30", "19:55", "20:00"])

    def test_raw_sip_and_ticker_as_traded(self):
        calls = []
        A.bars(["AAA"], "1Day", "2021-01-01", "2021-12-31", fetch=fake(calls))
        self.assertEqual((calls[0]["feed"], calls[0]["adjustment"], calls[0]["asof"]), ("sip", "raw", "-"))

    def test_rejected_symbol_is_dropped_not_fatal(self):
        def fetch(path, params):
            if "BAD" in params["symbols"].split(","):
                raise A.BadSymbol("BAD")
            return fake([])(path, params)
        rows = A.bars(["AAA", "BAD"], "1Day", "2021-01-01", "2021-12-31", fetch=fetch)
        self.assertEqual({r["symbol"] for r in rows}, {"AAA"})


def series(close, volume=1_000_000, step=0.02, first=date(2020, 10, 1), n=60):
    return [((first + timedelta(i)).isoformat(), close * (1 + step * (i % 2)), volume) for i in range(n)]


class Screen(unittest.TestCase):
    def run_screen(self, data, assets=None, actions=None, later=()):
        return A.screen("2020-10-01", "2020-12-31", data, assets or {}, actions or {}, later)[0]

    def test_uses_previous_quarter_only_and_keeps_names_absent_from_asset_lists(self):
        data = {"GONE": series(50), "NEW": series(50, first=date(2021, 1, 1)), "CHEAP": series(2)}
        self.assertEqual(self.run_screen(data), ["GONE"])

    def test_fund_name_filtered_unless_the_ticker_later_changed_hands(self):
        assets = {"OLD": {"symbol": "OLD", "name": "Some ETF", "exchange": "BATS"}}
        self.assertEqual(self.run_screen({"OLD": series(50)}, assets), [])
        self.assertEqual(self.run_screen({"OLD": series(50)}, assets, later=["OLD"]), ["OLD"])

    def test_rename_inside_window_is_stitched_once(self):
        changes = {"name_changes": [{"old_symbol": "AAA", "new_symbol": "BBB", "process_date": "2020-11-01"}]}
        data = {"AAA": series(50, n=31), "BBB": series(50, first=date(2020, 11, 1), n=29)}
        self.assertEqual(self.run_screen(data, actions=changes), ["BBB"])

    def test_warmup_quarter_added_only_for_newcomers(self):
        entry = lambda *s: {"picked": list(s), "successors": []}
        got = A.intraday_units({"2021Q1": entry("AAA"), "2022Q1": entry("AAA", "BBB")})
        extra = sorted((u[0], u[1]) for u in got if u[1].endswith(".q4"))
        self.assertEqual(extra, [("2021", "BBB.q4"), ("warmup2020", "AAA.q4"), ("warmup2020", "SPY.q4")])


@unittest.skipIf(pyarrow is None, "pyarrow not installed")
class Resume(unittest.TestCase):
    def test_second_run_fetches_nothing_and_damage_is_refetched(self):
        calls = []
        with tempfile.TemporaryDirectory() as d:
            run = lambda: A.acquire("intraday", units("AAA", "BBB"), out=d, fetch=fake(calls), free=PLENTY)
            self.assertEqual((run()["fetched"], run()["fetched"], len(calls)), (2, 0, 2))
            key = next(iter(json.loads((Path(d) / "checkpoint.json").read_text())))
            (Path(d) / key).write_bytes(b"damaged")
            self.assertEqual(run()["fetched"], 1)


if __name__ == "__main__":
    unittest.main()
