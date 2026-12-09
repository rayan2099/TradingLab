import unittest

from core import volume_study as S
from core import volume_study_feasibility as F


def obs(i, **kw):
    base = dict(id=("A", f"s{i}", 5), symbol="A", session=f"s{i}", quarter="2021Q1", direction=1, at_zone=False,
                slot=5, range_atr=1.0, body_share=0.5, atr_pct=0.05, prior_move_atr=0.0, market_from_open=0.0,
                liquidity=1e8, delay=1)
    return dict(base, **kw)


class Diagnostics(unittest.TestCase):
    def test_reuse_effective_size_and_unmatched(self):
        events = [obs(i, slot=5) for i in range(6)] + [obs(99, slot=20)]
        controls = [obs(100 + i, prior_move_atr=0.1 * i) for i in range(3)]
        got = S.match(events, controls, "intraday")
        d = F.diagnostics(got, controls, "intraday")
        self.assertEqual((d["events"], d["matched"], d["unmatched"], d["strict"]), (7, 6, 1, 6))
        self.assertEqual((d["unique_controls"], d["max_reuse"], d["strict_with_5_controls"]), (3, 6, 0))
        self.assertAlmostEqual(d["effective_control_size"], 3.0)

    def test_single_reused_control_has_effective_size_one(self):
        events = [obs(i) for i in range(5)]
        controls = [obs(100)]
        d = F.diagnostics(S.match(events, controls, "intraday"), controls, "intraday")
        self.assertAlmostEqual(d["effective_control_size"], 1.0)
        self.assertEqual(d["max_reuse"], 5)

    def test_weighted_difference_sees_imbalance(self):
        self.assertAlmostEqual(F.smd([1.0, 1.0, 1.0, 3.0], [0.0, 0.0], [1, 1]) > 0, True)
        events = [obs(i, body_share=0.6) for i in range(10)] + [obs(50, body_share=0.4)]
        controls = [obs(100 + i, body_share=0.5) for i in range(5)]
        d = F.diagnostics(S.match(events, controls, "intraday"), controls, "intraday")
        row = next(t for t in d["smd"] if t["covariate"] == "body share")
        self.assertGreater(row["after"], 0.5)

    def test_attribution_keeps_each_reference(self):
        rows = [dict(obs(1), status="HIGH", attribution={"class": "MIXED", "high": 1, "ordinary": 2,
                                                         "high_at_zone": 1, "ordinary_at_zone": 0, "references": 3})]
        self.assertEqual(F.reference_mix(rows), {("MIXED", True, False, False, True): 1})


if __name__ == "__main__":
    unittest.main()
