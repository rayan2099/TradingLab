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


# --- integration: the V5.2+ engine processes these patterns correctly --------------

BASE_MS = 1_760_000_000_000
STEP_MS = 300_000  # 5-minute bars


def mk(i, o, h, l, c, v=100):
    t = BASE_MS + i * STEP_MS
    return {'t': t, 'end': t + STEP_MS, 'o': o, 'h': h, 'l': l, 'c': c, 'v': v, 'short_session_bar': False}


class FakePlatform:
    def __init__(self, bars, cutoff):
        self.bars = bars; self.cutoff = cutoff; self.symbol = 'TEST'; self.cut = 0; self.frame = 5

    def read_frame(self, frame):
        return self.bars


def evaluate(pattern, reference, bars, prev_idx, comp_idx, prior_level=None):
    from qualification_v52 import evaluate as ev
    c = {'frame': 5, 'previous_t': bars[prev_idx]['t'], 't': bars[comp_idx]['t'],
         'known_at': bars[comp_idx]['end'], 'pattern': pattern, 'reference': reference,
         'course_rule': 'pattern.' + pattern, 'quality': 'sequence'}
    if prior_level is not None:
        c['prior_level'] = prior_level
    return ev(FakePlatform(bars, bars[-1]['end']), c)


class DeriveSide(unittest.TestCase):
    def test_side_of_candle_patterns(self):
        from qualification_v52 import derive_side
        self.assertEqual(derive_side({'pattern': 'above_sell'}, [])[0], 'buy')
        self.assertEqual(derive_side({'pattern': 'broken_buy'}, [])[0], 'buy')
        self.assertEqual(derive_side({'pattern': 'below_buy'}, [])[0], 'sell')
        self.assertEqual(derive_side({'pattern': 'false_break'}, [])[0], 'buy')
        self.assertEqual(derive_side({'pattern': 'false_breakout'}, [])[0], 'sell')


class EvaluateWiring(unittest.TestCase):
    def test_above_sell_supported(self):
        bars = [mk(0, 100, 101, 99, 100), mk(1, 99, 99.5, 98, 98.5), mk(2, 98.5, 100, 98, 100)]
        r = evaluate('above_sell', 99.5, bars, 1, 2)
        self.assertEqual(r['side'], 'buy'); self.assertEqual(r['gates']['pattern_geometry']['state'], 'SUPPORTED')

    def test_below_buy_supported(self):
        bars = [mk(0, 100, 101, 99, 100), mk(1, 100.5, 102, 100, 101.5), mk(2, 101, 101, 98.5, 99)]
        r = evaluate('below_buy', 100.0, bars, 1, 2)
        self.assertEqual(r['side'], 'sell'); self.assertEqual(r['gates']['pattern_geometry']['state'], 'SUPPORTED')

    def test_broken_buy_supported(self):
        bars = [mk(0, 100, 101, 99, 100), mk(1, 100.5, 102, 100.5, 101.5),
                mk(2, 101, 101, 99.9, 100.8), mk(3, 100.8, 103, 100.5, 102.5)]
        r = evaluate('broken_buy', 102.0, bars, 1, 3)
        self.assertEqual(r['side'], 'buy'); self.assertEqual(r['gates']['pattern_geometry']['state'], 'SUPPORTED')

    def test_wrong_reference_rejected(self):
        bars = [mk(0, 100, 101, 99, 100), mk(1, 99, 99.5, 98, 98.5), mk(2, 98.5, 100, 98, 100)]
        r = evaluate('above_sell', 999.0, bars, 1, 2)  # reference mismatch
        self.assertEqual(r['gates']['pattern_geometry']['state'], 'REJECTED')


class FalseBreakWiring(unittest.TestCase):
    def test_false_break_supported(self):
        bars = [mk(0, 100, 101, 99, 100), mk(1, 96, 97, 94.5, 96), mk(2, 96, 98, 95, 97.5)]
        r = evaluate('false_break', 97.0, bars, 1, 2, prior_level=95.0)  # breakout bar1 (l 94.5 < 95), close 97.5 > high 97
        self.assertEqual(r['side'], 'buy'); self.assertEqual(r['gates']['pattern_geometry']['state'], 'SUPPORTED')

    def test_false_breakout_supported(self):
        bars = [mk(0, 104, 105, 103, 104), mk(1, 105.5, 106, 104.8, 105), mk(2, 105, 105.2, 104, 104.5)]
        r = evaluate('false_breakout', 104.8, bars, 1, 2, prior_level=105.0)  # breakout bar1 (h 106 > 105), close 104.5 < low 104.8
        self.assertEqual(r['side'], 'sell'); self.assertEqual(r['gates']['pattern_geometry']['state'], 'SUPPORTED')

    def test_missing_prior_level_rejected(self):
        bars = [mk(0, 100, 101, 99, 100), mk(1, 96, 97, 94.5, 96), mk(2, 96, 98, 95, 97.5)]
        r = evaluate('false_break', 97.0, bars, 1, 2)  # no prior_level
        self.assertEqual(r['gates']['pattern_geometry']['state'], 'REJECTED')

    def test_detector_finds_both(self):
        from reasoning import detect_false_breaks
        # bar1 is a confirmed low pivot (l 96 < 97 and < 99); bar3 breaks it; bar4 closes above bar3's high
        bars = [mk(0, 100, 101, 99, 100), mk(1, 99, 99.5, 96, 98), mk(2, 98, 98.5, 97, 97.5),
                mk(3, 97.5, 98, 95, 97), mk(4, 97, 99, 96.5, 98.5)]
        pairs = {(c['pattern'], c['reference']) for c in detect_false_breaks(bars, 5)}
        self.assertIn(('false_break', 98.0), pairs)  # breakout bar3 high = 98


class DetectCandlePatterns(unittest.TestCase):
    def test_detects_all_three(self):
        from reasoning import detect_candle_patterns
        bars = [mk(0, 100, 101, 99, 100), mk(1, 99, 99.5, 98, 98.5), mk(2, 98.5, 100, 98, 100),  # above_sell
                mk(3, 100, 102, 100.5, 101.5), mk(4, 101, 101, 98.5, 99),                        # below_buy
                mk(5, 99, 102, 100.5, 101.5), mk(6, 101, 101, 99.9, 100.8), mk(7, 100.8, 103, 100.5, 102.5)]  # broken_buy
        got = detect_candle_patterns(bars, 5)
        pairs = {(c['pattern'], c['reference']) for c in got}
        self.assertIn(('above_sell', 99.5), pairs)
        self.assertIn(('below_buy', 100.5), pairs)
        self.assertIn(('broken_buy', 102.0), pairs)

    def test_nothing_when_no_threshold(self):
        from reasoning import detect_candle_patterns
        self.assertEqual(detect_candle_patterns([mk(0, 100, 101, 99, 100), mk(1, 99, 99.5, 98, 98.5)], 999), [])


class ScanWiring(unittest.TestCase):
    def test_extended_scan_discovers_candle_patterns(self):
        import tempfile
        from pathlib import Path
        from adaptive import Adaptive
        bars = [mk(0, 100, 101, 99, 100), mk(1, 100.5, 102, 100.5, 101.5),
                mk(2, 101, 101, 99.9, 100.8), mk(3, 100.8, 103, 100.5, 102.5)]  # broken_buy
        p = FakePlatform(bars, bars[-1]['end'])
        with tempfile.TemporaryDirectory() as t:
            a = Adaptive(p, Path(t) / 'run', (), max_advances=0, extended_scan=True)
            a.changes = [5, 15, 60]  # force a full re-scan
            a.scan()
            pats = {(c['pattern'], c['frame']) for c in a.candidates}
            self.assertIn(('broken_buy', 5), pats)
            self.assertIn(('broken_buy', 15), pats)

    def test_default_scan_does_not_discover_candle_patterns(self):
        import tempfile
        from pathlib import Path
        from adaptive import Adaptive
        bars = [mk(0, 100, 101, 99, 100), mk(1, 100.5, 102, 100.5, 101.5),
                mk(2, 101, 101, 99.9, 100.8), mk(3, 100.8, 103, 100.5, 102.5)]
        p = FakePlatform(bars, bars[-1]['end'])
        with tempfile.TemporaryDirectory() as t:
            a = Adaptive(p, Path(t) / 'run', (), max_advances=0)  # extended_scan defaults off
            a.changes = [5, 15, 60]
            a.scan()
            self.assertFalse(any(c['pattern'] == 'broken_buy' for c in a.candidates))


if __name__ == '__main__':
    unittest.main()
