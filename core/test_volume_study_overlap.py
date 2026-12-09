import unittest

import numpy as np

from core import volume_study as S
from core import volume_study_overlap as O


def sample(n=3000, seed=1):
    rng = np.random.default_rng(seed)
    x = rng.normal(size=(n, 3))
    g = (rng.random(n) < 1 / (1 + np.exp(-(0.9 * x[:, 0] - 1.0)))).astype(int)
    return rng, x, g


class Weights(unittest.TestCase):
    def test_overlap_weights_balance_included_covariates_exactly(self):
        rng, x, g = sample()
        w, e = O.overlap_weights(O.with_intercept(x), g, "binary")
        self.assertTrue(all(abs(O.weighted_smd(x[:, j], g, w)) < 1e-3 for j in range(3)))
        self.assertGreater(abs(O.weighted_smd(x[:, 0], g, np.ones(len(g)))), 0.3)      # unweighted is not balanced

    def test_cells_weights_give_a_common_population(self):
        rng, x, _ = sample(6000, 2)
        cell = rng.integers(0, 4, len(x)) * (rng.random(len(x)) < 1 / (1 + np.exp(-x[:, 0]))) + (rng.random(len(x)) < 0.3)
        cell = np.clip(cell, 0, 3)
        w, P = O.overlap_weights(O.with_intercept(x), cell, "cells")
        means = [np.average(x[cell == k, 0], weights=w[cell == k]) for k in range(4)]
        raw = [x[cell == k, 0].mean() for k in range(4)]
        self.assertLess(max(means) - min(means), 0.05)                       # close, not exact, for four cells
        self.assertLess(max(means) - min(means), (max(raw) - min(raw)) / 3)

    def test_common_population_equalises_cell_means(self):
        rng = np.random.default_rng(7)
        n = 8000
        x = rng.normal(size=(n, 2))
        zone = rng.random(n) < 1 / (1 + np.exp(-x[:, 0]))              # zone strata differ in x0
        high = rng.random(n) < 1 / (1 + np.exp(-(-1 + 0.8 * x[:, 1] + 0.5 * x[:, 0])))
        g = high.astype(int) + 2 * zone.astype(int)
        w, means = O.common_population_weights(O.with_intercept(x), g)
        for j in range(2):
            m = [np.average(x[g == k, j], weights=w[g == k]) for k in range(4)]
            self.assertLess(max(m) - min(m), 0.02)
        self.assertGreater(abs(means[0][1] - means[1][1]), 0.2)           # strata populations genuinely differ

    def test_kish_and_concentration(self):
        self.assertAlmostEqual(O.kish(np.ones(10)), 10.0)
        self.assertAlmostEqual(O.kish([1, 0, 0, 0]), 1.0)
        c = O.concentration([1] * 99 + [101])
        self.assertAlmostEqual(c["max_share"], 0.505)

    def test_support_rule_flags_extreme_units(self):
        e = np.concatenate([np.linspace(0.01, 0.02, 1000), [0.015, 0.5]])
        g = np.array([0] * 1000 + [1, 1])
        inside, (lo, hi) = O.support(e, g)
        self.assertTrue(inside[-2])
        self.assertFalse(inside[-1])


class Inference(unittest.TestCase):
    def test_pigeonhole_is_wider_than_one_way_when_both_clusters_matter(self):
        rng = np.random.default_rng(5)
        S_, N_ = 40, 25
        a_eff, b_eff = rng.normal(size=S_), rng.normal(size=N_)
        s = rng.integers(0, S_, 1500); i = rng.integers(0, N_, 1500)
        x = rng.normal(size=(1500, 2)); g = (rng.random(1500) < 0.4).astype(int)
        y = 0.2 * g + a_eff[s] + b_eff[i] + rng.normal(size=1500)
        r = O.infer(O.with_intercept(x), y, g, "binary", s, i, n=200)
        sch = r["schemes"]
        self.assertGreater(sch["pigeonhole"]["se"], sch["session"]["se"])
        self.assertGreater(sch["pigeonhole"]["se"], sch["stock"]["se"])
        lo, hi = sch["pigeonhole"]["ci9500"]
        self.assertTrue(lo < r["estimate"] < hi)

    def test_deterministic(self):
        rng, x, g = sample(800, 3)
        y = rng.normal(size=800); s = rng.integers(0, 20, 800); i = rng.integers(0, 10, 800)
        X = O.with_intercept(x)
        a = O.infer(X, y, g, "binary", s, i, n=30)
        b = O.infer(X, y, g, "binary", s, i, n=30)
        self.assertEqual(a["schemes"]["pigeonhole"]["se"], b["schemes"]["pigeonhole"]["se"])

    def test_interaction_estimator_recovers_cells(self):
        y = np.array([0.0, 0, 1, 1, 0, 0, 3, 3]); g = np.array([0, 0, 1, 1, 2, 2, 3, 3])
        self.assertAlmostEqual(O.interaction(y, g, np.ones(8)), (3 - 0) - (1 - 0))

    def test_precision_requirement_scales_with_assumptions(self):
        a = O.required_effective_n(0.05, 0.5)
        self.assertAlmostEqual(O.required_effective_n(0.10, 0.5), a / 4, places=3)
        self.assertAlmostEqual(O.required_effective_n(0.05, 0.5, design_effect=2), 2 * a, places=3)
        self.assertAlmostEqual(O.required_effective_n(0.05, 0.5, groups=4), 2 * a, places=3)


class Verdicts(unittest.TestCase):
    def test_holm_matches_hand_calculation(self):
        self.assertEqual(O.holm_adjust([0.01, 0.04, 0.03]), [0.03, 0.06, 0.06])

    def test_precision_failure_is_not_a_negative_finding(self):
        self.assertTrue(O.verdict_a1("H1", 0.0, 0.001, 1.0, precise=False).startswith("INSUFFICIENT"))

    def test_equivalence_needs_the_whole_interval_inside(self):
        self.assertTrue(O.verdict_a1("H1", 0.0, 0.01, 0.9, precise=True).startswith("NO MEANINGFUL"))
        self.assertTrue(O.verdict_a1("H1", 0.0, 0.03, 0.9, precise=True).startswith("INCONCLUSIVE"))

    def test_supported_requires_size_significance_and_attribution_stability(self):
        self.assertTrue(O.verdict_a1("H1", 0.12, 0.02, 0.001, precise=True).startswith("SUPPORTED"))
        self.assertTrue(O.verdict_a1("H1", 0.02, 0.003, 0.001, precise=True).startswith("DIFFERENCE BELOW"))
        self.assertTrue(O.verdict_a1("H1", 0.12, 0.02, 0.001, precise=True, high_only_estimate=-0.1).startswith("SENSITIVE"))
        self.assertTrue(O.verdict_a1("H1", 0.12, 0.02, 0.001, precise=True, robust=False).startswith("NOT ROBUST"))


class ZoneVariants(unittest.TestCase):
    def test_definitions_differ_as_documented(self):
        zone = {"type": "buying_candle", "lo": 10.0, "hi": 11.0, "age": 5, "prior_visits": 0}
        ref = {"l": 10.5, "h": 12.0, "c": 11.8}
        shape = {"lo": 11.2, "hi": 12.0}                  # gap-adjusted range excludes the zone
        hits0 = S.location(shape["lo"], shape["hi"], [zone])
        v = S.zone_variants([zone], ref, shape, hits0, 1.0)
        self.assertEqual((len(v["Z0"]), len(v["Z1"]), len(v["Z2"]), len(v["Z3"])), (0, 1, 1, 0))
        self.assertAlmostEqual(v["Z1"][0][4], 0.5 / 1.5)


if __name__ == "__main__":
    unittest.main()
