"""Tests for the candle-class-derived pattern primitives (methodology_v12.py).

Each primitive is sourced to docs/CANDLES_VOLUME_RULES.md (CVR) and the registry.
These are geometry tests only — source_interpretation, not empirical validation.
"""
import unittest

from methodology_v12 import close_above_sell, close_below_buy, broken_buy, false_breakout


def bar(o, h, l, c, v=100):
    return {'t': 0, 'end': 0, 'o': o, 'h': h, 'l': l, 'c': c, 'v': v, 'short_session_bar': False}


class CloseAboveSell(unittest.TestCase):
    def test_completes_on_close_above_sell_high(self):
        bars = [bar(100, 101, 99, 100),        # prev close 100
                bar(99, 99.5, 98, 98.5),        # selling: -1.5%
                bar(98.5, 100, 98, 100)]        # close 100 > sell high 99.5
        r = close_above_sell(bars, 1.0)
        self.assertEqual(r['state'], 'complete'); self.assertEqual(r['pattern'], 'above_sell')
        self.assertEqual(r['reference'], 99.5); self.assertEqual(r['sell_index'], 1); self.assertEqual(r['index'], 2)

    def test_no_selling_candle_is_pending(self):
        bars = [bar(100, 101, 99, 100), bar(100, 101, 99, 100.4), bar(100.4, 101, 99, 100.3)]
        self.assertEqual(close_above_sell(bars, 1.0)['state'], 'pending')

    def test_selling_candle_without_close_above_is_pending(self):
        bars = [bar(100, 101, 99, 100), bar(99, 99.5, 98, 98.5), bar(98.5, 99, 98, 98.8)]
        self.assertEqual(close_above_sell(bars, 1.0)['state'], 'pending')


class CloseBelowBuy(unittest.TestCase):
    def test_completes_on_close_below_buy_low(self):
        bars = [bar(100, 101, 99, 100),        # prev close 100
                bar(100.5, 102, 100, 101.5),    # buying: +1.5%
                bar(101, 101, 98.5, 99)]        # close 99 < buy low 100
        r = close_below_buy(bars, 1.0)
        self.assertEqual(r['state'], 'complete'); self.assertEqual(r['pattern'], 'below_buy')
        self.assertEqual(r['reference'], 100.0); self.assertEqual(r['index'], 2)

    def test_buying_candle_without_close_below_is_pending(self):
        bars = [bar(100, 101, 99, 100), bar(100.5, 102, 100, 101.5), bar(101.5, 102, 100.2, 101)]
        self.assertEqual(close_below_buy(bars, 1.0)['state'], 'pending')


class BrokenBuy(unittest.TestCase):
    def test_completes_break_then_close_above_high(self):
        bars = [bar(100, 101, 99, 100),        # prev close 100
                bar(100.5, 102, 100.5, 101.5),  # buying: +1.5%, high 102, low 100.5
                bar(101, 101, 99.9, 100.8),     # break: low 99.9 < 100.5
                bar(100.8, 103, 100.5, 102.5)]  # close 102.5 > high 102
        r = broken_buy(bars, 1.0)
        self.assertEqual(r['state'], 'complete'); self.assertEqual(r['pattern'], 'broken_buy')
        self.assertEqual(r['reference'], 102.0); self.assertEqual(r['buy_index'], 1)
        self.assertEqual(r['break_index'], 2); self.assertEqual(r['index'], 3)

    def test_close_above_without_break_is_pending(self):
        # the teacher: a close above the buying candle is NOT a pattern without the break first
        bars = [bar(100, 101, 99, 100), bar(100.5, 102, 100.5, 101.5), bar(101.5, 103, 101, 102.5)]
        self.assertEqual(broken_buy(bars, 1.0)['state'], 'pending')

    def test_break_without_recovery_is_pending(self):
        bars = [bar(100, 101, 99, 100), bar(100.5, 102, 100.5, 101.5), bar(101, 101, 99.9, 100.4)]
        self.assertEqual(broken_buy(bars, 1.0)['state'], 'pending')


class FalseBreakout(unittest.TestCase):
    def test_completes_wick_break_then_close_below_breakout_low(self):
        bars = [bar(104, 104, 103, 103.5),      # no break (h 104 <= 105)
                bar(104, 106, 104.5, 105.5),    # breakout by wick: h 106 > 105; low 104.5
                bar(105, 105.5, 103.5, 104)]    # close 104 < line 104.5
        r = false_breakout(bars, 105.0)
        self.assertEqual(r['state'], 'complete'); self.assertEqual(r['pattern'], 'false_breakout')
        self.assertEqual(r['reference'], 104.5); self.assertEqual(r['break_index'], 1); self.assertEqual(r['index'], 2)

    def test_break_without_close_below_is_pending(self):
        bars = [bar(104, 106, 104.5, 105.5), bar(105.5, 106, 104.6, 105.8)]
        self.assertEqual(false_breakout(bars, 105.0)['state'], 'pending')

    def test_no_break_is_pending(self):
        bars = [bar(104, 104.5, 103, 104), bar(104, 105, 103, 104.5)]
        self.assertEqual(false_breakout(bars, 105.0)['state'], 'pending')

    def test_invalid_prior_high_is_unknown(self):
        self.assertEqual(false_breakout([bar(104, 105, 103, 104)], 0)['state'], 'unknown')
        self.assertEqual(false_breakout([], 105)['state'], 'unknown')


if __name__ == '__main__':
    unittest.main()
