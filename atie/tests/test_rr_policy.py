"""OWNER_ECONOMIC_POLICY: mechanical minimum gross reward-to-risk 2.0 for long entry proposals (owner 2026-12-12)."""
import unittest

from atie import config as CF
from atie.tests.test_preflight import Base


class GrossRPolicy(Base):
    def run_with(self, k):
        ex, _, _, _ = self.entry_run(mutate=lambda e: e.update(target=round(e["entry"] + k * (e["entry"] - e["stop"]), 2)))
        return ex

    def test_below_two_is_refused_and_target_is_not_moved(self):
        ex = self.run_with(1.9)
        self.assertEqual(ex.stats["entries_accepted"], 0)
        self.assertEqual(ex.stats["rejected_min_gross_rr"], 1)
        ref = [r["payload"] for r in ex.journal.rows if r["kind"] == "entry_refused"][0]
        self.assertTrue(any("OWNER_ECONOMIC_POLICY" in x for x in ref["reasons"]))
        self.assertEqual(ex.pending_entries, {})

    def test_two_and_above_pass_and_net_is_reported_separately(self):
        for k in (2.05, 3.0):
            with self.subTest(k=k):
                td = self.td / f"k{k}"; td.mkdir(); old, self.td = self.td, td
                ex = self.run_with(k)
                self.td = old
                self.assertEqual(ex.stats["entries_accepted"], 1)
                q = [r["payload"] for r in ex.journal.rows if r["kind"] == "entry_queued"][0]["rr"]
                self.assertGreaterEqual(q["gross_r"], 2.0 - 1e-6)
                self.assertLess(q["net_r"], q["gross_r"])
                self.assertIn("target_above_every_held_high", q["target_vs_visible_history"])

    def test_exactly_two_with_unrounded_prices_passes_and_just_below_fails(self):
        for k, accepted in ((2.0, 1), (1.999999, 0)):
            with self.subTest(k=k):
                td = self.td / f"x{k}"; td.mkdir(); old, self.td = self.td, td
                ex, _, _, _ = self.entry_run(mutate=lambda e, k=k: e.update(stop=e["entry"] * 0.99, target=e["entry"] + k * (e["entry"] - e["entry"] * 0.99)))
                self.td = old
                self.assertEqual(ex.stats["entries_accepted"], accepted)

    def test_policy_cannot_be_loosened(self):
        c = CF.ATIEConfig()
        self.assertEqual(c.portfolio.min_gross_rr, 2.0)
        c.portfolio.min_gross_rr = 1.5
        with self.assertRaises(ValueError):
            CF.validate_config(c)


if __name__ == "__main__":
    unittest.main()
