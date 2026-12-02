"""Tests for the examination runner (examine.py)."""
import tempfile
import unittest
from pathlib import Path

from examine import examine_case
from mock_policy_v53 import Scripted
from test_v52 import platform, first_candidate
import registry


class ExamineDeterministic(unittest.TestCase):
    def test_records_abstain_examination(self):
        p = platform(); c = first_candidate(p)
        with tempfile.TemporaryDirectory() as t:
            exams = Path(t) / 'examinations.jsonl'
            entry, initial = examine_case(p, c, exams)
            rec = entry['record']
            self.assertEqual(rec['decision'], 'ABSTAIN')
            self.assertEqual(rec['agreement'], 'UNLABELED')
            self.assertEqual(rec['instrument'], 'AAPL')
            self.assertIn('pattern.engulf_bull', rec['rules_invoked'])
            self.assertIn('evaluate', rec['investigation_sequence'])
            self.assertTrue(registry.verify_chain(exams))
            self.assertEqual(registry.summary(exams)['total'], 1)
            self.assertEqual(initial['gates']['zone']['state'], 'UNKNOWN')  # fail-closed


class ExamineWithModel(unittest.TestCase):
    def test_records_proposal_with_entailment(self):
        p = platform(); c = first_candidate(p)
        with tempfile.TemporaryDirectory() as t:
            exams = Path(t) / 'examinations.jsonl'
            entry, _ = examine_case(p, c, exams, ask=Scripted([]))  # compliant mock -> proposal
            rec = entry['record']
            self.assertEqual(rec['decision'], 'PROPOSAL')
            self.assertEqual(rec['agreement'], 'UNLABELED')
            self.assertIn('model_investigate', rec['investigation_sequence'])
            self.assertIn('entailment', rec['investigation_sequence'])
            self.assertTrue(registry.verify_chain(exams))


class ExamineNoCandidate(unittest.TestCase):
    def test_no_candidate_raises(self):
        p = platform()
        with tempfile.TemporaryDirectory() as t:
            with self.assertRaises(ValueError):
                examine_case(p, None, Path(t) / 'examinations.jsonl')


if __name__ == '__main__':
    unittest.main()
