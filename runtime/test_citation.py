"""Tests for the citation contract."""
import unittest

import citation
import rule_registry as rr


class CitationContract(unittest.TestCase):
    def test_instruction_lists_all_rules(self):
        self.assertIn('zone.uptrend', citation.citation_instruction())
        self.assertIn('pattern.engulf_bull', citation.citation_instruction())

    def test_repair_filters_invented(self):
        self.assertEqual(citation.repair(['zone.uptrend', 'zone.sideways', 'trend.sideways']),
                         ['zone.uptrend'])

    def test_repair_never_substitutes(self):
        # invented rule must be dropped, not mapped to a similar valid one
        self.assertEqual(citation.repair(['zone.sideways']), [])

    def test_accept_rejects_invented(self):
        valid, invalid = citation.accept(['zone.uptrend', 'pattern.none'])
        self.assertEqual(valid, ['zone.uptrend'])
        self.assertEqual(invalid, ['pattern.none'])

    def test_repair_preserves_order_and_dedupes(self):
        self.assertEqual(citation.repair(['zone.uptrend', 'zone.uptrend', 'volume.above']),
                         ['zone.uptrend', 'volume.above'])


if __name__ == '__main__':
    unittest.main()
