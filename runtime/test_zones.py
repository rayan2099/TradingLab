"""Tests for deterministic zone observations (zones.py)."""
import unittest

import zones


BARS = [
    {'t': i, 'o': 10, 'h': 11, 'l': 9, 'c': 10.5, 'v': 100} for i in range(60)
]


def make_uptrend():
    # oscillating with upward drift -> real swing highs/lows that rise
    import math
    bars = []
    for i in range(60):
        wave = math.sin(i / 3.0) * 0.5
        base = 10.0 + i * 0.15 + wave
        bars.append({'t': i, 'o': base - 0.2, 'h': base + 0.4, 'l': base - 0.4, 'c': base + 0.2, 'v': 100})
    return bars


class SwingDetection(unittest.TestCase):
    def test_detects_swings(self):
        sw = zones.swing_points(make_uptrend(), lookback=3)
        self.assertGreaterEqual(len(sw['highs']), 1)
        self.assertGreaterEqual(len(sw['lows']), 1)

    def test_uptrend_classified(self):
        self.assertEqual(zones.trend(make_uptrend(), 3)['dir'], 'up')

    def test_downtrend_classified(self):
        bars = [{'t': i, 'o': 50 - i * 0.1, 'h': 50 - i * 0.1 + 1, 'l': 50 - i * 0.1 - 0.2,
                 'c': 50 - i * 0.1 + 0.5, 'v': 100} for i in range(60)]
        self.assertEqual(zones.trend(bars, 3)['dir'], 'down')


class BrokenLevels(unittest.TestCase):
    def test_broken_low_detected(self):
        bars = [{'t': i, 'o': 10, 'h': 11, 'l': 9, 'c': 10.5, 'v': 100} for i in range(30)]
        # a swing low at i=5 (price 9), then price closes below it at i=10 and stays below
        bars[5]['l'] = 8.0
        for i in range(10, 30):
            bars[i]['c'] = 7.5; bars[i]['l'] = 7.0; bars[i]['h'] = 8.2; bars[i]['o'] = 7.8
        breaks = zones.broken_levels(bars, lookback=2)
        self.assertGreaterEqual(len(breaks['broken_lows']), 1)

    def test_observation_not_interpretation(self):
        # a swing low alone does not produce a "buyer zone" verdict (no such field)
        obs = zones.observe(BARS, 3)
        self.assertNotIn('buyer_zone', obs)


if __name__ == '__main__':
    unittest.main()
