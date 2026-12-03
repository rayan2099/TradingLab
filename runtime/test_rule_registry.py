"""Regression tests for deterministic rule-citation validation (Priority 1)."""
import unittest

import rule_registry as rr


class CitationValidation(unittest.TestCase):
    def test_valid_rule_passes(self):
        self.assertEqual(rr.validate_rules(['zone.uptrend', 'pattern.engulf_bull']),
                         (['zone.uptrend', 'pattern.engulf_bull'], []))

    def test_invented_rule_rejected(self):
        valid, invalid = rr.validate_rules(['zone.sideways'])
        self.assertEqual(valid, [])
        self.assertEqual(invalid, ['zone.sideways'])

    def test_all_known_invented_rejected(self):
        for r in rr.KNOWN_INVENTED:
            _, invalid = rr.validate_rules([r])
            self.assertEqual(invalid, [r], r)

    def test_mixed_valid_and_invalid(self):
        valid, invalid = rr.validate_rules(['zone.uptrend', 'trend.sideways', 'pattern.none'])
        self.assertEqual(valid, ['zone.uptrend'])
        self.assertEqual(set(invalid), {'trend.sideways', 'pattern.none'})

    def test_abstain_with_empty_rules_is_ok(self):
        ok, _ = rr.validate_decision([], 'abstain', require_nonempty=True)
        self.assertTrue(ok)

    def test_concrete_decision_requires_rule(self):
        ok, reasons = rr.validate_decision([], 'exit', require_nonempty=True)
        self.assertFalse(ok)
        self.assertTrue(any('concrete_decision_without_rule' in r for r in reasons))

    def test_no_silent_substitution(self):
        # an invalid id must be flagged, not mapped to a similar valid one
        valid, invalid = rr.validate_rules(['zone.sideways'])
        self.assertEqual(valid, [])  # never substituted to zone.downtrend etc.

    def test_canonical_registry_nonempty_and_complete(self):
        self.assertGreaterEqual(len(rr.CANONICAL_RULES), 39)


if __name__ == '__main__':
    unittest.main()
