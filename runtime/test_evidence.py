"""Tests for evidence-grounded rule retrieval (evidence_v52.relevant_rule_ids)."""
import unittest

import evidence_v52 as ev


def gates(contacts=(), refs=(), ratio=None):
    return {
        'zone': {'contacts': [{'kind': k, 'price': p} for k, p in contacts]},
        'obstruction': {'references': [{'kind': k, 'price': p} for k, p in refs]},
        'volume': {'observations': {'ratio': ratio}},
    }


class LegacyMapping(unittest.TestCase):
    def test_no_gates_keeps_fixed_mapping(self):
        ids = ev.relevant_rule_ids({'course_rule': 'pattern.engulf_bull'}, 'buy')
        self.assertIn('volume.high', ids)      # expert volume rules still present in legacy mode
        self.assertIn('zone.uptrend', ids)
        self.assertIn('pattern.engulf_bull', ids)


class EvidenceGrounded(unittest.TestCase):
    def test_obstruction_rules_only_when_references_exist(self):
        no_refs = ev.relevant_rule_ids({'course_rule': 'pattern.engulf_bull'}, 'buy', gates())
        self.assertNotIn('zone.prior_high', no_refs)
        self.assertNotIn('zone.seller', no_refs)
        with_refs = ev.relevant_rule_ids({'course_rule': 'pattern.engulf_bull'}, 'buy',
                                         gates(refs=[('high', 101)]))
        self.assertIn('zone.prior_high', with_refs)
        self.assertIn('zone.seller', with_refs)

    def test_prior_low_rule_only_when_matching_contact_present(self):
        with_contact = ev.relevant_rule_ids({'course_rule': 'pattern.engulf_bull'}, 'buy',
                                            gates(contacts=[('low', 99)]))
        self.assertIn('zone.prior_low', with_contact)
        no_contact = ev.relevant_rule_ids({'course_rule': 'pattern.engulf_bull'}, 'buy', gates())
        self.assertNotIn('zone.prior_low', no_contact)

    def test_expert_volume_rules_never_included_grounded(self):
        ids = ev.relevant_rule_ids({'course_rule': 'pattern.engulf_bull'}, 'buy', gates(ratio=2.5))
        self.assertIn('volume.definition', ids)
        for expert in ('volume.high', 'volume.above', 'volume.below', 'volume.range', 'volume.cause'):
            self.assertNotIn(expert, ids)

    def test_sell_side_grounding(self):
        ids = ev.relevant_rule_ids({'course_rule': 'pattern.engulf_bear'}, 'sell',
                                   gates(contacts=[('high', 105)], refs=[('low', 95)]))
        self.assertIn('zone.prior_high', ids)   # high contact present
        self.assertIn('zone.prior_low', ids)    # obstruction (low below ref) present
        self.assertIn('zone.seller', ids)

    def test_course_rule_and_method_always_included(self):
        ids = ev.relevant_rule_ids({'course_rule': 'pattern.engulf_bull'}, 'buy', gates())
        self.assertIn('pattern.engulf_bull', ids)
        for m in ('method.entry', 'method.stop', 'method.stop5', 'method.confluence'):
            self.assertIn(m, ids)

    def test_grounded_is_smaller_than_legacy(self):
        grounded = ev.relevant_rule_ids({'course_rule': 'pattern.engulf_bull'}, 'buy', gates(contacts=[('low', 99)]))
        legacy = ev.relevant_rule_ids({'course_rule': 'pattern.engulf_bull'}, 'buy')
        self.assertLess(len(grounded), len(legacy))


class ObstructionDistance(unittest.TestCase):
    def test_obstacle_levels_carry_distance_pct(self):
        import qualification_v52 as q52
        from test_v52 import platform, first_candidate
        p = platform(); c = first_candidate(p)
        sections, _ = ev.build(q52.evaluate(p, c), c)
        ob = sections['obstruction.references']
        self.assertGreater(len(ob['items']), 0)
        for it in ob['items']:
            self.assertIn('distance_pct', it)
            self.assertAlmostEqual(it['distance_pct'], round(abs(it['price'] - c['reference']) / c['reference'] * 100, 4))


if __name__ == '__main__':
    unittest.main()
