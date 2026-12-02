"""Tests for the historical chart alignment engine (align.py)."""
import json
import unittest
from pathlib import Path

import align


ROWS = json.load(open(Path.home() / 'TradingLab_Data' / 'experiments' /
                      'alpaca_v5_20261202_114756' / 'AAPL' / 'dataset.json'))['rows']


class Align(unittest.TestCase):
    def test_date_disambiguation_recovers_exact_bar(self):
        t = ROWS[800]
        r = align.align_by_date(ROWS, t['t'], t['o'], t['h'], t['l'], t['c'])
        self.assertEqual(r['status'], 'ALIGNED')
        self.assertEqual(r['bar_index'], 800)

    def test_wrong_date_is_unresolved(self):
        t = ROWS[800]
        r = align.align_by_date(ROWS, t['t'] + 10 * 3600000, t['o'], t['h'], t['l'], t['c'])
        self.assertEqual(r['status'], 'UNRESOLVED')

    def test_ohlc_only_finds_some_bar(self):
        t = ROWS[800]
        r = align.align(ROWS, {'o': t['o'], 'h': t['h'], 'l': t['l'], 'c': t['c']})
        self.assertEqual(r['status'], 'ALIGNED')


if __name__ == '__main__':
    unittest.main()
