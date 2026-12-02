"""Convention-specific regression tests: the deterministic engine OWNS the teacher's
measurement conventions; the tests fail if a convention is mis-stated."""
import unittest

import compiler
import learning


class ConventionOwnership(unittest.TestCase):
    def test_gap_measured_open_to_close_not_prior_close(self):
        m = learning.CONCEPTS['candle.gap_up_sell']['measurement']
        self.assertEqual(m['from'], 'open')
        self.assertEqual(m['to'], 'close')
        self.assertEqual(m['NOT_from'], 'the prior close')

    def test_engulfing_reference_is_close(self):
        m = learning.CONCEPTS['pattern.engulf_bull']['measurement']
        self.assertIn('CLOSE', m['where'].upper())

    def test_buying_candle_threshold_by_timeframe(self):
        th = learning.CONCEPTS['candle.prominent_buy']['measurement']['thresholds']
        self.assertEqual(th[5], 1.0); self.assertEqual(th[15], 1.0)
        self.assertEqual(th[60], 3.0); self.assertEqual(th[10080], 10.0)

    def test_no_invented_volume_threshold(self):
        # the teacher judges volume by eye; the module must not hard-code a multiple
        m = learning.CONCEPTS['volume.definition']['measurement']
        self.assertIn('by eye', m['method'])

    def test_lesson4_stop5_is_not_the_general_rule(self):
        self.assertIn('lesson-4 example', learning.CONCEPTS['method.stop5']['exceptions'][0])


class Classification(unittest.TestCase):
    def test_class_counts(self):
        s = compiler.summary()
        self.assertGreaterEqual(s['coded'], 28)
        self.assertEqual(set(s['by_class']), set('ABCDEF'))

    def test_gap_is_convention_class(self):
        self.assertEqual(compiler.classify('candle.gap_up_sell'), 'B')

    def test_engulfing_is_executable(self):
        self.assertEqual(compiler.classify('pattern.engulf_bull'), 'A')

    def test_unresolved_rules_flagged(self):
        self.assertEqual(compiler.classify('pattern.div_bull'), 'F')


if __name__ == '__main__':
    unittest.main()
