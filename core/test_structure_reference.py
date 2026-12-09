"""TL-ISSUE-002: independent reference cases for the structural classifier (D-116). The expected state of each case is fixed BY CONSTRUCTION from the
D-116 text (legs of known highs and lows), not by running the classifier and not from a price change over N candles. Three implementations must agree:
core.structural_trend.classify_structure, the independent re-derivation core.swing_levels.state_from_swings (width 1) and the stated truth."""
from __future__ import annotations

import sys
import unittest
from datetime import datetime, timedelta
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
for p in (REPO, REPO / "scripts", REPO / "runtime", REPO / "practice"):
    sys.path.insert(0, str(p))

from core.market_tools import MarketView  # noqa: E402
from core.structural_trend import classify_structure  # noqa: E402
from core import swing_levels as SL  # noqa: E402
from core.test_market_tools import mk  # noqa: E402


def legs_to_bars(turns, step=1.0):
    """Closes that walk in straight steps between the turning prices; each candle opens at the previous close, wicks 0.01."""
    closes = [turns[0]]
    for a, b in zip(turns, turns[1:]):
        n = max(1, int(round(abs(b - a) / step)))
        closes += [a + (b - a) * (k / n) for k in range(1, n + 1)]
    bars, t = [], datetime(2026, 5, 4, 9, 30)
    prev = closes[0]
    for c in closes[1:]:
        while not (t.weekday() < 5 and 9 * 60 + 30 <= t.hour * 60 + t.minute < 15 * 60 + 45):
            t += timedelta(minutes=15)
        o = prev
        up = c >= o                                                  # an up candle wicks above, a down candle wicks below: turning points are strict, never tied
        bars.append(mk(t.strftime("%Y-%m-%d"), t.strftime("%H:%M"), 15, o, max(o, c) + (0.01 if up else 0.0), min(o, c) - (0.0 if up else 0.01), c))
        prev, t = c, t + timedelta(minutes=15)
    return bars


CASES = {
    "clean_uptrend": ([100, 110, 105, 115, 108, 120, 112, 125], "ESTABLISHED_UP"),
    "clean_downtrend": ([125, 115, 120, 108, 112, 100, 106, 95], "ESTABLISHED_DOWN"),
    "declining_leg_after_higher_high_is_corrective_not_down": ([100, 110, 105, 115, 108, 120, 116], "CORRECTIVE_IN_UPTREND"),
    "last_swing_low_broken_on_close": ([100, 110, 105, 115, 108, 120, 112, 104], "UNDETERMINED"),
    "equal_highs_range": ([100, 110, 100, 110, 100, 108], "UNDETERMINED"),
    "one_swing_high_only": ([100, 110, 104], "INSUFFICIENT"),
    "lower_high_but_higher_low_is_mixed": ([100, 120, 105, 115, 108, 112, 110], "UNDETERMINED"),
}


class TestReferenceCases(unittest.TestCase):
    def test_three_way_agreement_on_constructed_truth(self):
        for name, (turns, truth) in CASES.items():
            bars = legs_to_bars(turns)
            cut = bars[-1]["end"]
            a = classify_structure(bars, cut)["state"]
            b = SL.state_from_swings(bars, 1)["state"]
            self.assertEqual((name, a), (name, truth))
            self.assertEqual((name, b), (name, truth))

    def test_a_falling_price_alone_never_makes_a_downtrend(self):
        bars = legs_to_bars([100, 110, 105, 115, 108, 120, 100])        # a 17% fall from the last high, but the swings are still higher highs and lows
        self.assertNotEqual(classify_structure(bars, bars[-1]["end"])["state"], "ESTABLISHED_DOWN")

    def test_forty_bar_close_change_is_not_what_decides(self):
        # same 40-bar close change (up) with two different structures: the label follows the swings, not the change
        up = legs_to_bars([100, 110, 105, 115, 108, 120, 112, 125])
        range_up = legs_to_bars([100, 120, 105, 115, 108, 112, 110, 104, 126])
        for bars in (up, range_up):
            self.assertGreater(bars[-1]["c"], bars[max(0, len(bars) - 41)]["c"])
        self.assertNotEqual(classify_structure(up, up[-1]["end"])["state"], classify_structure(range_up, range_up[-1]["end"])["state"])

    def test_micro_swing_sensitivity_is_visible_in_the_evidence(self):
        # a strong rise with one small pullback low LOWER than the previous low: width 1 reads mixed; the swings op shows the lower low as evidence
        turns = [100, 110, 108, 118, 115, 125, 114, 135]
        bars = legs_to_bars(turns)
        self.assertEqual(classify_structure(bars, bars[-1]["end"])["state"], "UNDETERMINED")
        v = MarketView({15: bars}, "T", bars[-1]["end"])
        r = v.execute([{"op": "swings", "frame": 15, "widths": [1], "per_side": 5}])[0]["results"][0]
        lows = r["levels"]["width_1"]["lows"]
        self.assertIn("lower_low", [x.get("relation_to_previous_same_side") for x in lows])
        self.assertTrue(r["width_1_state_agrees_with_structure_op"])

    def test_swings_op_evidence_fields_and_no_structural_label(self):
        bars = legs_to_bars([100, 110, 105, 115, 108, 120, 112, 125])
        v = MarketView({15: bars}, "T", bars[-1]["end"])
        r = v.execute([{"op": "swings", "frame": 15, "widths": [1, 2], "per_side": 3}])[0]["results"][0]
        self.assertTrue(r["ok"])
        h = r["levels"]["width_1"]["highs"]
        self.assertEqual([x["price"] for x in h], [110.01, 115.01, 120.01])
        self.assertEqual([x.get("relation_to_previous_same_side") for x in h], [None, "higher_high", "higher_high"])
        for x in h:
            self.assertIn("confirmed_after", x)
            self.assertIn("still_unbroken_on_close", x)
        self.assertNotIn("structural", str(r["levels"]).replace("not structural", ""))      # no swing is labelled structural or internal
        self.assertIn("no owner approval", r["levels"]["width_2"]["d116_rule_status"])

    def test_causal_future_bars_do_not_change_the_swings(self):
        bars = legs_to_bars([100, 110, 105, 115, 108, 120, 112, 125])
        cut = bars[30]["end"]
        a = MarketView({15: bars[:31]}, "T", cut).execute([{"op": "swings", "frame": 15}])
        b = MarketView({15: bars}, "T", cut).execute([{"op": "swings", "frame": 15}])
        self.assertEqual(a, b)


class TestVolumeMeasurements(unittest.TestCase):
    def bars(self, vols):
        out, t = [], datetime(2026, 5, 4, 9, 30)
        for v in vols:
            while not (t.weekday() < 5 and 9 * 60 + 30 <= t.hour * 60 + t.minute < 15 * 60 + 45):
                t += timedelta(minutes=15)
            out.append(mk(t.strftime("%Y-%m-%d"), t.strftime("%H:%M"), 15, 10, 10.1, 9.9, 10, v=v))
            t += timedelta(minutes=15)
        return out

    def test_rank_percentile_distribution_hand_computed(self):
        bars = self.bars([100, 200, 300, 400, 250])          # last candle: 250 among prior [100, 200, 300, 400]
        v = MarketView({15: bars}, "T", bars[-1]["end"])
        r = v.execute([{"op": "volume", "frame": 15, "lookback": 4, "lookbacks": [2, 4], "n": 1}])[0]["results"][0]
        row = dict(zip(r["candles"]["columns"], r["candles"]["rows"][-1]))
        self.assertEqual((row["rank"], row["of"]), (3, 5))                       # 300 and 400 are higher
        self.assertEqual(row["ratio_to_prior_max"], 0.625)                       # 250 / 400
        self.assertEqual(row["ratio_to_previous_candle"], 0.625)                 # 250 / 400
        self.assertEqual(row["share_of_prior_below"], 0.5)                       # 100 and 200 are below, of 4
        self.assertEqual(row["rank_by_lookback"], {"2": [3, 3], "4": [3, 5]})
        d = r["distribution_of_prior_candles"]
        self.assertEqual((d["min"], d["max"], d["mean"], d["window_candles"]), (100, 400, 250.0, 4))
        self.assertNotIn("class", " ".join(k for k in row))                      # no invented volume class

    def test_same_time_of_day_comparison(self):
        vols = []
        for day in range(4):                                   # 25 bars a day (09:30 to 15:30 starts); the 10:00 slot is the 3rd bar
            vols += [100 + day * 10 if k == 2 else 50 for k in range(25)]
        vols[77] = 500                                         # day 4 (index 75 to 99), slot 10:00
        bars = self.bars(vols)
        v = MarketView({15: bars}, "T", bars[77]["end"])         # cutoff right after the 10:00 candle of the last day
        r = v.execute([{"op": "volume", "frame": 15, "lookback": 5, "same_slot_days": 3, "n": 1}])[0]["results"][0]
        row = dict(zip(r["candles"]["columns"], r["candles"]["rows"][-1]))
        st = row["same_time_of_day"]
        self.assertEqual((st["time"], st["previous_days_used"], st["rank"], st["of"]), ("10:00", 3, 1, 4))
        self.assertEqual(st["ratio_to_median"], round(500 / 110, 3))   # previous slots 100, 110, 120 -> median 110

    def test_bad_lookbacks_refused(self):
        bars = self.bars([1, 2, 3, 4])
        r = MarketView({15: bars}, "T", bars[-1]["end"]).execute([{"op": "volume", "frame": 15, "lookbacks": [1]}])[0]["results"][0]
        self.assertFalse(r["ok"])


if __name__ == "__main__":
    unittest.main()
