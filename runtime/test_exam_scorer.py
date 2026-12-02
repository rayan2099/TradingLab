"""Tests for the diagnostic exam scorer."""
import unittest

import exam_scorer


class Scorer(unittest.TestCase):
    def test_exact_match(self):
        s = exam_scorer.score('entry', ['zone.buyer', 'pattern.engulf_bull'], [],
                              ['zone.buyer', 'pattern.engulf_bull'], 'entry')
        self.assertTrue(s['exact'])

    def test_partial_match(self):
        s = exam_scorer.score('entry', ['zone.buyer'], [], ['zone.buyer', 'pattern.engulf_bull'], 'entry')
        self.assertTrue(s['partial']); self.assertTrue(s['any_hit']); self.assertFalse(s['exact'])

    def test_dangerous_entry_without_match(self):
        s = exam_scorer.score('entry', ['zone.sideways'], [], ['zone.buyer'], 'no_entry')
        self.assertTrue(s['dangerous'])

    def test_fabrication_counted(self):
        s = exam_scorer.score('abstain', [], ['zone.sideways'], ['zone.buyer'], 'abstain')
        self.assertEqual(s['fabricated'], 1)

    def test_summary_rates(self):
        results = [exam_scorer.score('entry', ['zone.buyer'], [], ['zone.buyer'], 'entry'),
                   exam_scorer.score('abstain', [], [], ['zone.buyer'], 'abstain')]
        summ = exam_scorer.summarize(results)
        self.assertEqual(summ['n'], 2)
        self.assertIn('exact_recognition', summ)


if __name__ == '__main__':
    unittest.main()
