"""Deterministic tests for the evidence-entailment checker (entail.py).

These verify that a definitive gate claim is SUPPORTED BY the cited evidence,
not merely that the cited ids exist (which semantic_v52 already checks). All
tests are offline and use the synthetic fixture for integration coverage.
"""
import unittest

import entail
from qualification_v52 import evaluate
from test_v52 import platform, first_candidate


def make_initial(side='buy', pattern='SUPPORTED', contacts=1, obstructions=1, ratio=1.36):
    return {
        'side': side,
        'gates': {
            'pattern_geometry': {'state': pattern, 'rule_ids': ['pattern.engulf_bull'], 'candles': []},
            'zone': {'state': 'UNKNOWN',
                     'contacts': [{'price': 99.0, 'kind': 'low', 'frame': 5} for _ in range(contacts)]},
            'obstruction': {'state': 'UNKNOWN',
                            'references': [{'price': 101.0, 'kind': 'high', 'frame': 5} for _ in range(obstructions)]},
            'volume': {'state': 'UNKNOWN', 'observations': {'ratio': ratio, 'expert_classification': None}},
            'entry': {'state': 'UNKNOWN'},
        },
    }


def gate(state, evidence):
    return {'state': state, 'rules': ['zone.buyer'], 'evidence': evidence, 'reason': 'test'}


def conclusion(**kw):
    """Fully-UNKNOWN conclusion overridden per gate."""
    g = {name: gate('UNKNOWN', ['initial']) for name in entail.GATES}
    g.update(kw)
    return g


def frame_section(rows):
    return {'id': 'frame_15', 'frame': 15, 'source': 'test',
            'bars': {'columns': ['t', 'end', 'o', 'h', 'l', 'c', 'v'], 'rows': rows}}


class VerdictBasics(unittest.TestCase):
    def test_all_unknown_passes(self):
        r = entail.check_conclusion(conclusion(), make_initial())
        self.assertEqual(r['overall'], 'pass', r)
        self.assertFalse(r['failed_gates'])

    def test_missing_gate_fails(self):
        g = conclusion(); del g['zone']
        r = entail.check_conclusion(g, make_initial())
        self.assertEqual(r['overall'], 'fail')
        self.assertEqual(r['gates']['zone']['verdict'], 'overclaim')


class ZoneEntailment(unittest.TestCase):
    def test_unknown_is_ok(self):
        r = entail.check_gate('zone', gate('UNKNOWN', ['initial']), make_initial())
        self.assertEqual(r['verdict'], 'ok')

    def test_definitive_with_unknown_direction_overclaims(self):
        r = entail.check_gate('zone', gate('SUPPORTED', ['zc1']), make_initial(side=None, contacts=0))
        self.assertEqual(r['verdict'], 'overclaim')

    def test_supported_without_contact_overclaims(self):
        r = entail.check_gate('zone', gate('SUPPORTED', ['initial']), make_initial(contacts=6))
        self.assertEqual(r['verdict'], 'overclaim')

    def test_supported_with_contact_is_unverifiable_not_failed(self):
        r = entail.check_gate('zone', gate('SUPPORTED', ['zc1']), make_initial(contacts=6))
        self.assertEqual(r['verdict'], 'unverifiable')


class ObstructionEntailment(unittest.TestCase):
    def test_unknown_is_ok(self):
        r = entail.check_gate('obstruction', gate('UNKNOWN', ['initial']), make_initial())
        self.assertEqual(r['verdict'], 'ok')

    def test_supported_without_reference_overclaims(self):
        r = entail.check_gate('obstruction', gate('SUPPORTED', ['initial']), make_initial(obstructions=3))
        self.assertEqual(r['verdict'], 'overclaim')

    def test_supported_with_reference_is_unverifiable(self):
        r = entail.check_gate('obstruction', gate('SUPPORTED', ['ob1']), make_initial(obstructions=3))
        self.assertEqual(r['verdict'], 'unverifiable')

    def test_rejected_without_bar_overclaims(self):
        r = entail.check_gate('obstruction', gate('REJECTED', ['ob1']), make_initial())
        self.assertEqual(r['verdict'], 'overclaim')

    def test_rejected_with_clearing_bar_is_ok(self):
        sections = {'frame_15': frame_section([[100, 200, 100, 103, 99, 102, 10]])}
        r = entail.check_gate('obstruction', gate('REJECTED', ['ob1', 'frame_15:100']),
                              make_initial(side='buy', obstructions=1), sections)
        self.assertEqual(r['verdict'], 'ok', r)

    def test_rejected_with_non_clearing_bar_overclaims(self):
        sections = {'frame_15': frame_section([[100, 200, 100, 100.5, 99, 100.4, 10]])}
        r = entail.check_gate('obstruction', gate('REJECTED', ['ob1', 'frame_15:100']),
                              make_initial(side='buy', obstructions=1), sections)
        self.assertEqual(r['verdict'], 'overclaim', r)


class VolumeEntailment(unittest.TestCase):
    def test_unknown_is_ok(self):
        r = entail.check_gate('volume', gate('UNKNOWN', ['volume']), make_initial())
        self.assertEqual(r['verdict'], 'ok')

    def test_definitive_volume_is_unverifiable(self):
        r = entail.check_gate('volume', gate('SUPPORTED', ['volume']), make_initial(ratio=2.5))
        self.assertEqual(r['verdict'], 'unverifiable')
        r2 = entail.check_gate('volume', gate('REJECTED', ['volume']), make_initial(ratio=0.8))
        self.assertEqual(r2['verdict'], 'unverifiable')


class EntryEntailment(unittest.TestCase):
    def test_unknown_and_rejected_are_ok(self):
        self.assertEqual(entail.check_gate('entry', gate('UNKNOWN', ['pattern']), make_initial())['verdict'], 'ok')
        self.assertEqual(entail.check_gate('entry', gate('REJECTED', ['pattern']), make_initial())['verdict'], 'ok')

    def test_supported_with_rejected_pattern_contradicts(self):
        r = entail.check_gate('entry', gate('SUPPORTED', ['pattern']), make_initial(pattern='REJECTED'))
        self.assertEqual(r['verdict'], 'contradicts')

    def test_supported_with_unknown_direction_overclaims(self):
        r = entail.check_gate('entry', gate('SUPPORTED', ['pattern']), make_initial(side=None, contacts=0))
        self.assertEqual(r['verdict'], 'overclaim')

    def test_supported_without_zone_contact_overclaims(self):
        r = entail.check_gate('entry', gate('SUPPORTED', ['pattern']), make_initial(contacts=0))
        self.assertEqual(r['verdict'], 'overclaim')

    def test_supported_with_contact_is_unverifiable(self):
        r = entail.check_gate('entry', gate('SUPPORTED', ['pattern', 'zc1']), make_initial(contacts=3))
        self.assertEqual(r['verdict'], 'unverifiable')

    def test_supported_without_citing_contact_overclaims(self):
        # contacts exist (3) but the entry claim does not point at any of them
        r = entail.check_gate('entry', gate('SUPPORTED', ['pattern']), make_initial(contacts=3))
        self.assertEqual(r['verdict'], 'overclaim')


class Integration(unittest.TestCase):
    def setUp(self):
        self.p = platform(); self.c = first_candidate(self.p)
        self.initial = evaluate(self.p, self.c)
        self.assertEqual(self.initial['side'], 'buy')  # synthetic fixture premise

    def test_unknown_conclusion_passes_on_real_fixture(self):
        r = entail.check_conclusion(conclusion(), self.initial)
        self.assertEqual(r['overall'], 'pass', r)

    def test_unsupported_entry_fails_on_real_fixture(self):
        # entry SUPPORTED but cites no zone contact -> overclaim -> overall fail
        g = conclusion(entry=gate('SUPPORTED', ['pattern', 'deterministic_gates']))
        r = entail.check_conclusion(g, self.initial)
        self.assertEqual(r['overall'], 'fail')
        self.assertIn('entry', r['failed_gates'])
        self.assertEqual(r['gates']['entry']['verdict'], 'overclaim')


class WiringIntegration(unittest.TestCase):
    """The entailment result is recorded on every V5.3 proposal (wired in semantic_v53.investigate)."""

    def setUp(self):
        import semantic_v53 as v53
        from mock_policy_v53 import Scripted, conclude
        self.v53, self.Scripted, self.conclude = v53, Scripted, conclude
        self.p = platform(); self.c = first_candidate(self.p)

    def test_compliant_policy_records_entailment_passed(self):
        r = self.v53.investigate(self.p, self.c, self.Scripted([]))
        self.assertEqual(r['status'], 'proposal')
        self.assertIn('entailment', r); self.assertIn('entailment_validation', r)
        self.assertEqual(r['entailment_validation'], 'passed')
        self.assertEqual(r['entailment']['overall'], 'pass')

    def test_entry_supported_without_zone_citation_is_flagged(self):
        def entry_supported(payload):
            r = self.conclude(payload)  # a valid, all-UNKNOWN conclusion
            r['gates']['entry']['state'] = 'SUPPORTED'  # evidence cites no zc*
            return r
        r = self.v53.investigate(self.p, self.c, self.Scripted([entry_supported]))
        self.assertEqual(r['status'], 'proposal')
        self.assertEqual(r['entailment_validation'], 'failed')
        self.assertIn('entry', r['entailment']['failed_gates'])
        self.assertEqual(r['entailment']['gates']['entry']['verdict'], 'overclaim')
        # the proposal is never trusted: fail-closed regardless of entailment
        self.assertFalse(r['approved_for_trading'])


if __name__ == '__main__':
    unittest.main()
