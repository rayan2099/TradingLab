"""Synthetic tests only (D-133). No market data is read."""
import math
import unittest

from core import volume_study as S


def bar(c, d="d", o=None, h=None, l=None, v=100):
    o = c if o is None else o
    return {"d": d, "o": o, "h": max(o, c) if h is None else h, "l": min(o, c) if l is None else l, "c": c, "v": v}


def day(i):
    return f"2021-{1 + i // 28:02d}-{1 + i % 28:02d}"


def series(closes):
    return [bar(c, day(i), h=c + 0.5, l=c - 0.5) for i, c in enumerate(closes)]


def session(d, volumes=None, close=960):
    five = [{"d": d, "m": m, "o": 10, "h": 10.1, "l": 9.9, "c": 10, "v": 100} for m in range(570, close + 5, 5)]
    out = S.candles_15m(five, close)
    for slot, v in (volumes or {}).items():
        out[0][slot]["v"] = v
    return out


class Candles(unittest.TestCase):
    def test_closing_auction_bar_is_kept_apart_from_the_1545_candle(self):
        candles, after = session("2021-01-04")
        self.assertEqual((len(candles), candles[-1]["v"], [b["m"] for b in after]), (26, 300, [960]))

    def test_first_candle_and_half_days_are_not_eligible_but_exist(self):
        candles, _ = session("2021-01-04")
        self.assertEqual((candles[0]["complete"], candles[0]["eligible"], candles[1]["eligible"]), (True, False, True))
        half, after = session("2021-11-26", close=780)
        self.assertEqual((len(half), after[0]["m"], any(c["eligible"] for c in half)), (14, 780, False))

    def test_missing_five_minute_bar_makes_candle_incomplete(self):
        five = [{"d": "x", "m": m, "o": 1, "h": 1, "l": 1, "c": 1, "v": 1} for m in range(570, 960, 5) if m != 590]
        self.assertFalse(S.candles_15m(five)[0][1]["complete"])


class Volume(unittest.TestCase):
    def history(self, n, last, slot_volume=None):
        out = []
        for i in range(n):
            out += session(day(i), {3: slot_volume} if slot_volume else None)[0]
        today = session(day(n), {3: last})[0]
        return out + today, len(out) + 3

    def test_needs_both_conditions(self):
        candles, i = self.history(20, 301)
        self.assertEqual(S.volume_status_15m(candles, i)["status"], "HIGH")
        candles, i = self.history(20, 400, slot_volume=500)
        got = S.volume_status_15m(candles, i)
        self.assertEqual((got["status"], got["above_same_slot_20"]), ("ORDINARY", False))

    def test_equal_is_not_higher_and_short_history_is_insufficient(self):
        candles, i = self.history(20, 300)
        self.assertEqual(S.volume_status_15m(candles, i)["status"], "ORDINARY")
        candles, i = self.history(19, 999)
        self.assertEqual(S.volume_status_15m(candles, i)["status"], "INSUFFICIENT")

    def test_later_candles_change_nothing(self):
        candles, i = self.history(22, 301)
        before = S.volume_status_15m(candles, i)
        self.assertEqual(S.volume_status_15m(candles + session("2021-12-01", {3: 10 ** 9})[0], i), before)

    def test_daily_ten_day_rule(self):
        days = series([10] * 11)
        days[10]["v"] = 101
        self.assertEqual(S.volume_status_daily(days, 10)["status"], "HIGH")
        days[0]["v"] = 101
        self.assertEqual(S.volume_status_daily(days, 10)["status"], "ORDINARY")
        self.assertEqual(S.volume_status_daily(days, 9)["status"], "INSUFFICIENT")


class Splits(unittest.TestCase):
    def test_only_splits_already_effective_are_applied(self):
        days = [bar(400, "2021-01-04", v=10), bar(100, "2021-02-01", v=40)]
        early = S.adjust(days[:1], [("2021-02-01", 4)], "2021-01-15")
        self.assertEqual((early[0]["c"], early[0]["v"]), (400, 10))
        late = S.adjust(days, [("2021-02-01", 4)], "2021-02-01")
        self.assertEqual([(b["c"], b["v"]) for b in late], [(100, 40), (100, 40)])
        self.assertTrue(S.crosses_reset(["2021-01-20"], "2021-01-04", "2021-02-01"))


class Confirmation(unittest.TestCase):
    def make(self, *later):
        s = [bar(10, h=11, l=9), bar(10, h=11, l=9)] + [bar(c, h=h, l=l) for c, h, l in later]
        return [dict(x, complete=True) for x in s]

    def test_confirm_wick_invalidate_and_expire(self):
        got = S.confirmation(self.make((10, 10.5, 8.5), (11.5, 12, 10)), 1)
        self.assertEqual((got["state"], got["delay"], got["wick_below"]), ("CONFIRMED", 2, True))
        self.assertEqual(S.confirmation(self.make((8.9, 10, 8.8), (12, 12, 9)), 1)["state"], "INVALIDATED")
        self.assertEqual(S.confirmation(self.make((11, 11, 10)), 1)["state"], "EXPIRED")

    def test_gap_extends_boundaries_without_changing_raw(self):
        r = S.gap_range(bar(12, h=12.5, l=11.5), 10)
        self.assertEqual((r["lo"], r["hi"], r["raw_lo"], r["gap"], r["gap_size"]), (10, 12.5, 11.5, "up", 1.5))

    def test_one_event_per_confirming_candle(self):
        c = lambda t, s, trig: {"ref_time": t, "status": s, "trigger": trig}
        got = S.one_event_per_trigger([c(1, "HIGH", 5), c(2, "ORDINARY", 5), c(3, "ORDINARY", 6),
                                       c(4, "ORDINARY", 6), c(5, "INSUFFICIENT", 7)])
        self.assertEqual([(g["trigger"], g["status"], g["ref_time"]) for g in got], [(5, "HIGH", 1), (6, "ORDINARY", 4)])

    def test_horizon_stays_inside_the_session(self):
        s = [dict(bar(10 + i), complete=True) for i in range(26)]
        self.assertEqual(S.horizon_15m(s, 22)["state"], "TOO_LATE")
        got = S.horizon_15m(s, 21)
        self.assertEqual((got["entry"], got["state"]), (32, "OK"))
        self.assertAlmostEqual(got["ret"], 35 / 32 - 1)

    def test_daily_horizon_separates_overnight(self):
        days = [bar(10)] + [bar(11, o=10) for _ in range(5)]
        got = S.horizon_daily(days, 0)
        self.assertAlmostEqual(got["regular_log"], 5 * math.log(1.1))
        self.assertAlmostEqual(got["overnight_log"], 4 * math.log(10 / 11))


class Zones(unittest.TestCase):
    UP = [20, 19, 18, 17, 18, 19, 20, 21, 22]          # bottom at index 3, then a departure

    def test_bottom_needs_right_side_candles_and_departure(self):
        self.assertFalse([z for z in S.zones(series(self.UP[:6])) if z["type"] == "prior_low"])
        found = [z for z in S.zones(series(self.UP)) if z["type"] == "prior_low"]
        self.assertEqual((found[0]["origin"], found[0]["known_at_close_of"]), (day(3), day(6)))

    def test_close_below_removes_the_zone(self):
        self.assertFalse([z for z in S.zones(series(self.UP + [15])) if z["type"] == "prior_low"])

    def test_zone_older_than_lookback_is_dropped(self):
        self.assertFalse([z for z in S.zones(series(self.UP + [22] * 130)) if z["origin"] == day(3)])

    def test_seller_mirror_finds_a_top(self):
        down = [40 - c for c in self.UP]
        self.assertTrue([z for z in S.zones(series(down), side=-1) if z["type"] == "prior_high"])

    def test_overlap_share(self):
        z = {"lo": 10, "hi": 11, "type": "x"}
        self.assertEqual(S.location(10.5, 11.5, [z])[0]["overlap"], 0.5)
        self.assertEqual(S.location(11.1, 12, [z]), [])


class Returns(unittest.TestCase):
    def test_departure_then_first_and_second_return(self):
        days = series([10, 10, 11, 12, 10.6, 11.5, 12, 10.6])
        got = S.returns_to(days, 1)
        self.assertEqual([(g["index"], g["rank"]) for g in got], [(4, 1), (7, 2)])

    def test_no_departure_or_broken_first_means_no_return(self):
        self.assertEqual(S.returns_to(series([10, 10, 10.2, 10.1]), 1), [])
        self.assertEqual(S.returns_to(series([10, 10, 9, 12, 10]), 1), [])

    def test_return_that_closes_through_still_counts(self):
        got = S.returns_to(series([10, 10, 11.5, 9]), 1)
        self.assertEqual((got[0]["index"], got[0]["closed_below_on_return"]), (3, True))


class MatchingAndStatistics(unittest.TestCase):
    def obs(self, session_, **kw):
        base = dict(symbol="A", quarter="2021Q1", direction=1, at_zone=False, slot=5, range_atr=1.0, body_share=0.5,
                    atr_pct=0.05, prior_move_atr=0.0, market_from_open=0.0, liquidity=1e8, delay=1, outcome=0.0,
                    session=session_)
        return dict(base, **kw)

    def test_same_session_and_other_zone_status_are_never_controls(self):
        e = self.obs("s1", outcome=1.0)
        controls = [self.obs("s1"), self.obs("s2", at_zone=True), self.obs("s3", outcome=0.5),
                    self.obs("s4", range_atr=2.0)]
        got = S.match([e], controls, "intraday")[0]
        self.assertEqual([c["session"] for c in got["controls"]], ["s3"])
        self.assertAlmostEqual(S.paired_differences([got])[0]["diff"], 0.5)

    def test_relaxation_order_and_shape_never_relaxed(self):
        got = S.match([self.obs("s1")], [self.obs("s2", slot=7)], "intraday")[0]
        self.assertEqual(got["relaxation_step"], 2)
        self.assertEqual(S.match([self.obs("s1")], [self.obs("s2", body_share=0.9)], "intraday")[0]["controls"], [])

    def test_matching_ignores_outcomes(self):
        controls = [self.obs(f"s{i}", outcome=i) for i in range(2, 12)]
        a = S.match([self.obs("s1")], controls, "intraday")[0]["controls"]
        b = S.match([self.obs("s1")], [dict(c, outcome=-c["outcome"]) for c in controls], "intraday")[0]["controls"]
        self.assertEqual([c["session"] for c in a], [c["session"] for c in b])

    def test_daily_controls_with_overlapping_windows_are_skipped(self):
        d = lambda i, **kw: dict(self.obs(f"s{i}", session_index=i, year=2021, market_prior_10=0.0,
                                          departure_pct=0.04, age=20), **kw)
        got = S.match([d(10)], [d(12), d(30)], "daily")[0]
        self.assertEqual([c["session"] for c in got["controls"]], ["s30"])

    def test_missing_previous_candle_uses_last_completed_close(self):
        s = [dict(bar(10), complete=True), {"complete": False}, dict(bar(12), complete=True),
             dict(bar(13), complete=True)]
        self.assertEqual(S.confirmation(s, 2)["state"], "CONFIRMED")

    def test_interaction_and_bootstrap_are_deterministic(self):
        rows = [{"diff": 1.0 + i % 3, "session": i, "at_zone": True} for i in range(60)]
        rows += [{"diff": 0.0 + i % 3, "session": i, "at_zone": False} for i in range(60)]
        self.assertAlmostEqual(S.effect(rows, interaction=True), 1.0)
        one = S.cluster_bootstrap(rows, "session", True, n=500)
        self.assertEqual(one, S.cluster_bootstrap(rows, "session", True, n=500))
        self.assertTrue(one["low"] <= 1.0 <= one["high"] and one["p"] < 0.05)

    def test_weighted_bootstrap_matches_the_paired_mean_and_sees_reused_controls(self):
        events = [self.obs(f"s{i}", outcome=1.0 + (i % 2), symbol=f"E{i}") for i in range(40)]
        controls = [self.obs(f"c{i}", outcome=float(i % 3), symbol=f"C{i}") for i in range(40)]
        pairs = lambda picks: [{"event": e, "controls": [controls[j] for j in p], "relaxation_step": 0}
                               for e, p in zip(events, picks)]
        spread = pairs([[i] for i in range(40)])
        reused = pairs([[i % 3] for i in range(40)])
        for m in (spread, reused):
            got = S.bootstrap_effect(m, False, lambda o: o["session"], n=500)
            self.assertAlmostEqual(got["estimate"], S.effect(S.paired_differences(m)))
        wide = S.bootstrap_effect(reused, False, lambda o: o["session"], n=500)
        narrow = S.bootstrap_effect(spread, False, lambda o: o["session"], n=500)
        self.assertGreater(wide["high"] - wide["low"], narrow["high"] - narrow["low"])
        self.assertEqual(wide, S.bootstrap_effect(reused, False, lambda o: o["session"], n=500))

    def test_holm_and_verdicts(self):
        self.assertEqual(S.holm({"H1": 0.01, "H2": 0.04, "H3": 0.03}), {"H1": 0.03, "H3": 0.06, "H2": 0.06})
        self.assertEqual(S.verdict("H1", 0.01, -0.2, 0.2, 0.9, True, True), "INCONCLUSIVE")
        self.assertEqual(S.verdict("H1", 0.0, -0.01, 0.01, 0.9, True, True), "NO MEANINGFUL DIFFERENCE DETECTED")
        self.assertTrue(S.verdict("H3", 1.0, 0.5, 1.5, 0.001, False, True).startswith("INCONCLUSIVE"))
        self.assertEqual(S.clip(9), 5.0)


if __name__ == "__main__":
    unittest.main()
