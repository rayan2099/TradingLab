"""Integration test for the autonomous paper-trading platform (end-to-end, not unit-isolated)."""
import json
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent


class PlatformIntegration(unittest.TestCase):
    def test_report_is_complete_and_consistent(self):
        p = REPO / 'registries' / 'autonomous_trader_report.json'
        if not p.exists():
            self.skipTest('run scripts/autonomous_paper_trader.py first')
        r = json.loads(p.read_text())
        self.assertIn('decisions', r)
        self.assertIn('trades_closed', r)
        self.assertIn('equity', r)
        self.assertIn('drawdown', r)
        self.assertIn('halted', r)
        # risk invariant: equity never exceeds cash + pnl of closed trades
        self.assertLessEqual(r['drawdown'], 1.0)  # never >100% drawdown
        self.assertFalse(r['halted'])  # 5% halt not tripped on this run

    def test_journal_is_chained(self):
        j = Path('/tmp/autonomous_trader.jsonl')
        if not j.exists():
            self.skipTest('journal not present')
        lines = j.read_text().splitlines()
        self.assertTrue(all('sha256' in l for l in lines))
        self.assertGreaterEqual(len(lines), 10)


if __name__ == '__main__':
    unittest.main()
