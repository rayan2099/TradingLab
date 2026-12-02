"""Tests for the Learning Engine (learning.py)."""
import unittest

import learning as L


class ConceptModules(unittest.TestCase):
    def test_every_concept_has_full_structure(self):
        required = ('ar', 'definition', 'measurement', 'visual_triggers', 'applicable_when',
                    'positive_examples', 'counterexamples', 'exceptions', 'common_mistakes',
                    'relationships', 'deterministic', 'exam_cases')
        for cid, c in L.CONCEPTS.items():
            for k in required:
                self.assertIn(k, c, (cid, k))

    def test_measurement_convention_is_explicit(self):
        g = L.CONCEPTS['candle.gap_up_sell']
        self.assertEqual(g['measurement']['from'], 'open')
        self.assertEqual(g['measurement']['to'], 'close')
        self.assertEqual(g['measurement']['NOT_from'], 'the prior close')

    def test_gap_counterexample_recorded(self):
        # B001-011: "prior closed below, not engulfed" is a counterexample for engulfing
        e = L.CONCEPTS['pattern.engulf_bull']
        self.assertTrue(any('B001-011' in x for x in e['counterexamples']))


class Retrieval(unittest.TestCase):
    def test_gap_feature_maps_to_gap_rules(self):
        self.assertEqual(L.retrieve(['gap']), ['candle.gap_down_buy', 'candle.gap_up_sell'])

    def test_investigation_prompt_has_ordered_checklist(self):
        p = L.investigation_prompt()
        self.assertIn('gap', p)
        self.assertIn('volume candle', p)
        self.assertIn('1.', p)


if __name__ == '__main__':
    unittest.main()
