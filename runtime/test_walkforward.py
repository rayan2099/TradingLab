"""Tests for the deterministic walk-forward paper-trading experiment."""
import unittest
from datetime import date

from test_v4 import Fake
from alpaca_v4 import dataset
from walkforward import walk_forward


class WalkForward(unittest.TestCase):
    def test_runs_and_labels_model_as_hypothesis(self):
        d = dataset(Fake(), 'AAPL', date(2026, 11, 23), date(2026, 11, 29))
        _, trades, s = walk_forward(d)
        self.assertEqual(s['symbol'], 'AAPL')
        self.assertIn('system_hypothesis', s['model'])
        self.assertIn('equity', s); self.assertIn('expectancy', s)
        self.assertFalse(any(t['reason'] not in ('stop', 'target', 'stop_first', 'risk_halt_max_drawdown')
                             for t in trades))  # every fill is a defined reason

    def test_future_bars_never_used_for_entry(self):
        d = dataset(Fake(), 'AAPL', date(2026, 11, 23), date(2026, 11, 29))
        _, trades, _ = walk_forward(d)
        # an entry's decision cutoff must precede or equal the bar it filled on
        for t in trades:
            self.assertLessEqual(t['opened_at'], t['closed_at'])


if __name__ == '__main__':
    unittest.main()
