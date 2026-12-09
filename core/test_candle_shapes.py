"""TL-ISSUE-002: candle shape facts, candidates, completion and causality. Expected values are computed by hand."""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
for p in (REPO, REPO / "scripts", REPO / "runtime", REPO / "practice"):
    sys.path.insert(0, str(p))

from core import candle_shapes as CS  # noqa: E402
from core.market_tools import MarketView  # noqa: E402
from core.test_market_tools import mk  # noqa: E402


def cb(o, h, l, c):
    return {"o": o, "h": h, "l": l, "c": c}


def kinds(b, params=None):
    return {x["kind"] for x in CS.candidates(CS.geometry(b), params)}


class TestGeometryAndCandidates(unittest.TestCase):
    def test_pin_bar_hand_computed(self):
        g = CS.geometry(cb(10.90, 11.0, 10.0, 10.95))      # range 1.0, body 0.05, upper 0.05, lower 0.90
        self.assertEqual((g["range"], g["body"], g["upper_wick"], g["lower_wick"]), (1.0, 0.05, 0.05, 0.9))
        self.assertEqual((g["body_share"], g["lower_wick_share"], g["upper_wick_share"], g["body_middle_position"]), (0.05, 0.9, 0.05, 0.925))
        self.assertEqual(g["lower_wick_to_body"], 18.0)
        self.assertIn("pin_bar", kinds(cb(10.90, 11.0, 10.0, 10.95)))
        self.assertNotIn("shooting_star", kinds(cb(10.90, 11.0, 10.0, 10.95)))

    def test_colour_does_not_matter_for_pin_bar(self):
        self.assertIn("pin_bar", kinds(cb(10.95, 11.0, 10.0, 10.90)))   # red body, same geometry (his text: colour does not matter)

    def test_shooting_star_is_the_mirror(self):
        self.assertIn("shooting_star", kinds(cb(10.10, 11.0, 10.0, 10.05)))
        self.assertNotIn("pin_bar", kinds(cb(10.10, 11.0, 10.0, 10.05)))

    def test_doji_spinning_top_base_candle(self):
        k = kinds(cb(10.50, 11.0, 10.0, 10.51))             # body 0.01 of range 1.0, wicks 0.49 and 0.50
        self.assertTrue({"doji", "spinning_top", "base_candle"} <= k)
        self.assertNotIn("pin_bar", k)
        self.assertNotIn("doji", kinds(cb(10.30, 11.0, 10.0, 10.70)))   # body share 0.4

    def test_marubozu_needs_exact_zero_wicks_and_zero_range_is_safe(self):
        self.assertEqual(kinds(cb(10.0, 11.0, 10.0, 11.0)), {"marubozu"})
        self.assertEqual(kinds(cb(10.0, 10.0, 10.0, 10.0)), set())     # no range: no shape, no crash
        g = CS.geometry(cb(10.0, 10.0, 10.0, 10.0))
        self.assertIsNone(g["body_share"])

    def test_numeric_flags_are_labelled_engineering_and_overridable(self):
        flag = [x for x in CS.candidates(CS.geometry(cb(10.90, 11.0, 10.0, 10.95))) if x["kind"] == "pin_bar"][0]
        self.assertEqual(flag["basis"], "engineering_candidate_not_methodologically_approved")
        self.assertNotIn("pin_bar", kinds(cb(10.90, 11.0, 10.0, 10.95), {"pin_lower_wick_to_body_min": 30}))
        self.assertIn("not from the teacher", CS.PARAM_LABEL)
        # base candle and marubozu carry no engineering number
        base = [x for x in CS.candidates(CS.geometry(cb(10.50, 11.0, 10.0, 10.51))) if x["kind"] == "base_candle"][0]
        self.assertNotIn("engineering", base["basis"])

    def test_every_spec_cites_sources_and_a_rule(self):
        for k, v in CS.SPEC.items():
            self.assertTrue(v["sources"] and v["description"] and v["completion_rule"], k)


class TestCompletionAndOp(unittest.TestCase):
    def bars(self, closes_after, shape=(10.90, 11.0, 10.0, 10.95)):
        out = [mk("2026-05-04", "09:30", 15, 10.9, 11.1, 10.8, 10.9), mk("2026-05-04", "09:45", 15, 10.9, 11.1, 10.8, 10.9), mk("2026-05-04", "10:00", 15, *shape)]
        for n, c in enumerate(closes_after):
            h, m = divmod(10 * 60 + 15 + 15 * n, 60)
            out.append(mk("2026-05-04", f"{h}:{m:02d}", 15, c, c + 0.1, c - 0.1, c))
        return out

    def view(self, bars):
        return MarketView({15: bars}, "T", bars[-1]["end"])

    def row(self, bars, kind):
        r = self.view(bars).execute([{"op": "shapes", "frame": 15, "n": 10, "kinds": [kind]}])[0]["results"][0]
        self.assertTrue(r["ok"], r)
        return [c for c in r["candles"] if c["candle"].endswith("10:00")][0]

    def test_pin_confirmed_negated_pending(self):
        self.assertEqual(self.row(self.bars([11.2]), "pin_bar")["shapes"][0]["completion"]["state"], "confirmed")     # closes above its high 11.0
        self.assertEqual(self.row(self.bars([9.9]), "pin_bar")["shapes"][0]["completion"]["state"], "negated")        # closes below its low 10.0
        self.assertEqual(self.row(self.bars([10.5]), "pin_bar")["shapes"][0]["completion"]["state"], "pending")       # inside the range
        self.assertEqual(self.row(self.bars([]), "pin_bar")["shapes"][0]["completion"]["state"], "pending")           # nothing after it yet

    def test_first_decisive_close_wins(self):
        c = self.row(self.bars([9.9, 11.5]), "pin_bar")["shapes"][0]["completion"]
        self.assertEqual(c["state"], "negated")                                                                         # the low broke first

    def test_shooting_star_confirms_below(self):
        sh = (10.10, 11.0, 10.0, 10.05)
        self.assertEqual(self.row(self.bars([9.9], sh), "shooting_star")["shapes"][0]["completion"]["state"], "confirmed")

    def test_session_break_stops_follow_up(self):
        bars = self.bars([])
        bars.append(mk("2026-05-05", "09:30", 15, 12, 12.1, 11.9, 12.0))      # next session: not a follow-up of the 05-04 candle
        r = self.row(bars, "pin_bar")
        self.assertEqual(r["candles_after_in_session"], 0)
        self.assertEqual(r["shapes"][0]["completion"]["state"], "pending")

    def test_causal_future_bars_do_not_change_rows(self):
        bars = self.bars([10.5, 11.2])
        now = MarketView({15: bars[:3]}, "T", bars[2]["end"]).execute([{"op": "shapes", "frame": 15, "n": 10}])
        later = MarketView({15: bars}, "T", bars[2]["end"]).execute([{"op": "shapes", "frame": 15, "n": 10}])   # cutoff keeps the extra bars out
        self.assertEqual(now, later)

    def test_bad_params_are_refused(self):
        r = self.view(self.bars([10.5])).execute([{"op": "shapes", "frame": 15, "params": {"pin_made_up": 3}}])[0]["results"][0]
        self.assertFalse(r["ok"])
        r = self.view(self.bars([10.5])).execute([{"op": "shapes"}])[0]["results"][0]
        self.assertFalse(r["ok"])


if __name__ == "__main__":
    unittest.main()
