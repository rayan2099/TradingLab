"""Exposure, aggregate-risk, position-count, drawdown-latch and stop-distance limits of PortfolioGuard, one scenario each."""
import unittest
from types import SimpleNamespace

from atie.config import PortfolioConfig
from atie.replay import PortfolioGuard


def account(positions=(), equity=1000.0, halted=False):
    return SimpleNamespace(halted=halted, equity=lambda prices: equity, positions={i: p for i, p in enumerate(positions)})


def pos(sym, qty, entry, stop):
    return {"symbol": sym, "qty": qty, "entry_fill": entry, "stop": stop}


class Guard(unittest.TestCase):
    def setUp(self):
        self.g = PortfolioGuard(PortfolioConfig())
        self.g.new_bar_time(1_700_000_000_000, 1000.0)

    def reasons(self, acct, sym="AAA", entry=100.0, stop=99.0, pending=None, prices=None):
        return self.g.refuse_reasons(acct, sym, entry, stop, pending or {}, prices or {})

    def test_clean_account_has_no_reason(self):
        self.assertEqual(self.reasons(account()), [])

    def test_stop_distance_over_three_percent_is_refused(self):
        self.assertTrue(any("stop" in r for r in self.reasons(account(), entry=100.0, stop=96.9)))
        self.assertEqual(self.reasons(account(), entry=100.0, stop=97.0), [])

    def test_three_positions_is_the_ceiling(self):
        a = account([pos("P1", 1, 10, 9), pos("P2", 1, 10, 9), pos("P3", 1, 10, 9)])
        self.assertTrue(any("max open positions" in r for r in self.reasons(a)))

    def test_pending_order_counts_toward_the_ceiling_and_blocks_a_duplicate_symbol(self):
        a = account([pos("P1", 1, 10, 9), pos("P2", 1, 10, 9)])
        self.assertTrue(any("already" in r for r in self.reasons(a, sym="AAA", pending={"AAA": {}})))
        self.assertTrue(any("max open positions" in r for r in self.reasons(a, sym="CCC", pending={"AAA": {}})))

    def test_aggregate_open_risk_at_three_percent_blocks_new_entries(self):
        a = account([pos("P1", 10, 100, 97)])                               # risk 30 = 3% of 1000
        self.assertTrue(any("open risk" in r for r in self.reasons(a)))

    def test_no_leverage_gross_exposure_at_equity_blocks_new_entries(self):
        a = account([pos("P1", 10, 100, 99.5)], equity=1000.0)               # gross 1000 = 100% of equity
        self.assertTrue(any("gross exposure" in r for r in self.reasons(a, prices={"P1": 100.0})))

    def test_halted_account_is_refused(self):
        self.assertTrue(any("halted" in r for r in self.reasons(account(halted=True))))

    def test_config_refuses_leverage_and_shorting(self):
        from atie.config import ATIEConfig, validate_config
        for field, val in (("max_gross_exposure_pct", 1.5), ("long_only", False)):
            c = ATIEConfig(); setattr(c.portfolio, field, val)
            with self.assertRaises(ValueError):
                validate_config(c)


if __name__ == "__main__":
    unittest.main()
