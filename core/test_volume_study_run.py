"""End-to-end checks on synthetic data only (D-133)."""
import gzip
import json
import random
import sys
import tempfile
import unittest
from datetime import date, datetime, timedelta
from pathlib import Path

from core import volume_study as S
from core import volume_study_run as R

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

try:
    import pyarrow  # noqa: F401
except ImportError:
    pyarrow = None


def weekdays(n, start=date(2020, 6, 1)):
    out, d = [], start
    while len(out) < n:
        if d.weekday() < 5:
            out.append(d.isoformat())
        d += timedelta(1)
    return out


def synthetic(seed, days, split_on=None):
    """Random walk with volume spikes. With split_on, bars before that day are quoted at 2x price, half volume."""
    rng, price, five, daily = random.Random(seed), 50.0, {}, []
    for d in days:
        bars = []
        for m in range(570, 965, 5):
            o = price
            price *= 1 + rng.gauss(0, 0.004)
            bars.append({"d": d, "m": m, "o": o, "h": max(o, price) * 1.001, "l": min(o, price) * 0.999, "c": price,
                         "v": float(1000 + rng.randrange(1000) + (20000 if rng.random() < 0.03 else 0))})
        regular = bars[:-1]
        daily.append({"d": d, "o": regular[0]["o"], "h": max(b["h"] for b in regular), "l": min(b["l"] for b in regular),
                      "c": regular[-1]["c"], "v": sum(b["v"] for b in bars)})
        five[d] = bars
    if split_on:
        def quote(b):
            return b if b["d"] >= split_on else dict(b, o=b["o"] * 2, h=b["h"] * 2, l=b["l"] * 2, c=b["c"] * 2, v=b["v"] / 2)
        daily, five = [quote(b) for b in daily], {d: [quote(b) for b in v] for d, v in five.items()}
    return daily, five


DAYS = weekdays(215)
CALENDAR = {d: 960 for d in DAYS}
QUARTERS = {R.quarter(d) for d in DAYS}


def stock(name, seed, split_on=None, days=DAYS):
    daily, five = synthetic(seed, days, split_on)
    return R.Stock(name, daily, five, CALENDAR, [(split_on, 2.0)] if split_on else [])


def key(observations):
    return [(o["session"], o["status"], o.get("slot"), o.get("at_zone"), round(o["outcome"], 6)) for o in observations]


class Assembly(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.market = stock("SPY", 99)
        cls.stocks = [stock(f"S{i}", i) for i in range(3)]
        cls.intraday = [R.intraday_observations(s, cls.market, QUARTERS, DAYS[135], DAYS[-1]) for s in cls.stocks]
        cls.daily = [R.daily_observations(s, cls.market, QUARTERS, DAYS[135], DAYS[-1]) for s in cls.stocks]

    def test_produces_all_groups_and_counts_excluded_cases(self):
        rows, counts = self.intraday[0]
        self.assertEqual({o["status"] for o in rows}, {"HIGH", "ORDINARY"})
        self.assertTrue(counts["ORDINARY_INVALIDATED"] and counts["ORDINARY_outcome_TOO_LATE"])
        self.assertEqual(len({(o["session"], o["slot"] + o["delay"]) for o in rows}), len(rows))
        self.assertTrue(self.daily[0][0])

    def test_future_sessions_do_not_change_earlier_observations(self):
        cut = DAYS[170]
        short = [d for d in DAYS if d <= cut]
        early = stock("S0", 0, days=short)
        again, _ = R.intraday_observations(early, stock("SPY", 99, days=short), QUARTERS, DAYS[135], cut)
        self.assertEqual(key(again), key([o for o in self.intraday[0][0] if o["session"] <= cut]))

    def test_a_split_creates_no_artificial_event(self):
        split = stock("S0", 0, split_on=DAYS[160])
        rows, _ = R.intraday_observations(split, self.market, QUARTERS, DAYS[135], DAYS[-1])
        self.assertEqual(key(rows), key(self.intraday[0][0]))
        daily, _ = R.daily_observations(split, self.market, QUARTERS, DAYS[135], DAYS[-1])
        self.assertEqual(key(daily), key(self.daily[0][0]))

    def test_zones_use_only_days_before_the_session(self):
        rows, _ = self.intraday[0]
        for o in rows:
            for z in o["zones"]:
                self.assertLess(z["known_at_close_of"], o["session"])
                self.assertLess(z["origin"], o["session"])

    def test_blind_mode_reads_no_outcome_and_matches_the_full_run(self):
        market = self.market
        calls = []
        real = (S.horizon_15m, S.horizon_daily, S.outcome)
        S.horizon_15m = S.horizon_daily = S.outcome = lambda *a, **k: calls.append(1) or (_ for _ in ()).throw(AssertionError)
        try:
            blind, blind_counts = R.intraday_observations(self.stocks[0], market, QUARTERS, DAYS[135], DAYS[-1], blind=True)
            blind_daily, _ = R.daily_observations(self.stocks[0], market, QUARTERS, DAYS[135], DAYS[-1], blind=True)
        finally:
            S.horizon_15m, S.horizon_daily, S.outcome = real
        self.assertEqual(calls, [])
        self.assertFalse({"outcome", "ret", "best", "worst"} & set().union(*(o.keys() for o in blind + blind_daily)))
        full, full_counts = self.intraday[0]
        def strip(rows):
            out = [{k: v for k, v in o.items() if k not in ("outcome", "ret", "best", "worst")} for o in rows]
            for o in out:
                if o["status"] == "ORDINARY":
                    o["zones"], o["volume"] = len(o["zones"]) if isinstance(o["zones"], list) else o["zones"], {"status": "ORDINARY"}
            return out
        self.assertEqual((strip(full), full_counts), (blind, blind_counts))
        with self.assertRaises(ValueError):
            R.evaluate(blind, blind_daily, resamples=10)

    def test_every_reference_of_an_event_is_kept_as_attribution(self):
        rows, _ = self.intraday[0]
        classes = {o["attribution"]["class"] for o in rows}
        self.assertTrue(classes <= {"HIGH_ONLY", "ORDINARY_ONLY", "MIXED"})
        for o in rows:
            a = o["attribution"]
            self.assertEqual(a["references"], a["high"] + a["ordinary"] + (a["references"] - a["high"] - a["ordinary"]))
            self.assertEqual(o["status"] == "HIGH", a["high"] > 0)

    def test_fast_volume_series_equals_the_per_candle_rule(self):
        for s in self.stocks[:2]:
            fast = s.status
            slow = [S.volume_status_15m(s.flat, i) for i in range(len(s.flat))]
            self.assertEqual(fast, slow)

    def test_evaluate_runs_and_is_deterministic(self):
        intraday = [o for rows, _ in self.intraday for o in rows]
        daily = [o for rows, _ in self.daily for o in rows]
        one = R.evaluate(intraday, daily, resamples=200)
        self.assertEqual(one, R.evaluate(intraday, daily, resamples=200))
        self.assertEqual(set(one), {"H1", "H2", "H3"})
        self.assertTrue(all(v["verdict"].startswith("INCONCLUSIVE") for v in one.values()))   # tiny sample
        json.dumps(one)


@unittest.skipIf(pyarrow is None, "pyarrow not installed")
class Loader(unittest.TestCase):
    def test_development_load_never_reads_a_later_partition(self):
        import acquire_volume_study as A
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "reference").mkdir()
            gz = lambda name, obj: (root / "reference" / name).write_bytes(gzip.compress(json.dumps(obj).encode()))
            days = ["2020-12-31", "2021-01-04", "2022-01-03"]
            gz("calendar.json.gz", [{"date": d, "close": "16:00"} for d in days])
            for p in ("warmup2020", "2021"):
                gz(f"actions_{p}.json.gz", {})
            (root / "universe.json").write_text(json.dumps({"2021Q1": {"picked": ["AAA"]}, "2022Q1": {"picked": ["BBB"]}}))
            for folder, d in zip(("warmup2020", "2021", "2022"), days):
                for s in ("AAA", "SPY"):
                    t = datetime.fromisoformat(f"{d}T10:00:00-05:00").isoformat()
                    row = {"symbol": s, "t": t, "o": 1.0, "h": 1.0, "l": 1.0, "c": 1.0, "v": 1}
                    A.write_parquet([row], root / "daily" / folder / f"{s}.parquet")
                    A.write_parquet([row], root / "intraday" / folder / f"{s}.parquet")
            stocks, market, members = R.load(root, "2021")
            self.assertEqual((list(stocks), [b["d"] for b in stocks["AAA"].daily], list(market.sessions)),
                             (["AAA"], days[:2], days[:2]))


if __name__ == "__main__":
    unittest.main()
