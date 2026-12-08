"""Offline tests for the D-131 downloader: guards and resume. No network."""
import json
import sys
import tempfile
import unittest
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
        times = ("2021-03-15T13:30:00Z", "2021-03-15T19:55:00Z", "2021-03-15T20:00:00Z")
        return {"bars": {s: [dict(BAR, t=t) for t in times] for s in params["symbols"].split(",")}}
    return fetch


class Guards(unittest.TestCase):
    def test_refuses_below_disk_floor_before_any_request(self):
        calls = []
        with tempfile.TemporaryDirectory() as d, self.assertRaises(A.DiskFloor):
            A.acquire("daily", 2021, ["AAA"], out=d, fetch=fake(calls), free=2 * 1000 ** 3)
        self.assertEqual(calls, [])

    def test_refuses_years_outside_authorization(self):
        for year in (2020, 2024, 2026):
            with self.assertRaises(ValueError):
                A.bars(["AAA"], "1Day", year, fetch=fake([]))

    def test_intraday_keeps_regular_session_only(self):
        rows = A.bars(["AAA"], "5Min", 2021, fetch=fake([]))
        self.assertEqual([r["t"][11:16] for r in rows], ["13:30", "19:55"])

    def test_raw_prices_and_sip_feed(self):
        calls = []
        A.bars(["AAA"], "1Day", 2021, fetch=fake(calls))
        self.assertEqual((calls[0]["feed"], calls[0]["adjustment"]), ("sip", "raw"))


@unittest.skipIf(pyarrow is None, "pyarrow not installed")
class Resume(unittest.TestCase):
    def test_second_run_fetches_nothing_and_damage_is_refetched(self):
        calls = []
        with tempfile.TemporaryDirectory() as d:
            first = A.acquire("intraday", 2021, ["AAA", "BBB"], out=d, fetch=fake(calls), free=PLENTY)
            again = A.acquire("intraday", 2021, ["AAA", "BBB"], out=d, fetch=fake(calls), free=PLENTY)
            self.assertEqual((first["fetched"], again["fetched"], len(calls)), (2, 0, 2))
            key = next(iter(json.loads((Path(d) / "checkpoint.json").read_text())))
            (Path(d) / key).write_bytes(b"damaged")
            self.assertEqual(A.acquire("intraday", 2021, ["AAA", "BBB"], out=d, fetch=fake(calls), free=PLENTY)["fetched"], 1)


if __name__ == "__main__":
    unittest.main()
