"""Integration tests: the knowledge graph + three-dimension validation enforce the canonical
registry in the decision path (not just isolated unit tests)."""
import unittest

import knowledge_graph as kg
import rule_registry as rr


class Provenance(unittest.TestCase):
    def test_inferred_concepts_flagged(self):
        self.assertEqual(kg.provenance('zone.current')['status'], 'inferred')
        self.assertEqual(kg.provenance('candle.gap_up_sell')['status'], 'teacher_stated')

    def test_hypotheses_excluded_from_canonical(self):
        # a hypothetical rule is not canonical
        self.assertFalse(kg.is_canonical('zone.sideways'))


class ThreeDimValidation(unittest.TestCase):
    def test_citation_invalid_rejected(self):
        ok, dims = kg.validate_decision(['zone.sideways'], [])
        self.assertFalse(ok)
        self.assertTrue(dims['citation'])

    def test_evidence_missing_flagged(self):
        ok, dims = kg.validate_decision(['candle.gap_up_sell'], ['trend up', 'volume high'])
        self.assertFalse(ok)
        self.assertTrue(any('no_supporting_observation' in r for r in dims['evidence']))

    def test_evidence_present_passes(self):
        ok, dims = kg.validate_decision(['candle.gap_up_sell'], ['gap', 'open above prior high', 'falls'])
        self.assertTrue(ok)

    def test_contextual_wrong_side_rejected(self):
        ok, dims = kg.validate_decision(['candle.gap_up_sell'], ['gap'], context={'side': 'buy'})
        self.assertFalse(ok)
        self.assertTrue(any('wrong_side' in r for r in dims['contextual']))

    def test_contradictory_pair_detected(self):
        self.assertTrue(kg.contradict('zone.uptrend', 'zone.downtrend'))
        self.assertFalse(kg.contradict('zone.uptrend', 'volume.above'))

    def test_prerequisites_map(self):
        self.assertIn('zone.prior_low', kg.prerequisites('zone.buyer'))
        self.assertIn('method.entry', kg.prerequisites('method.stop'))


if __name__ == '__main__':
    unittest.main()
