"""Tests for the hybrid retrieval + dynamic investigation engines."""
import unittest

import retrieval
import investigation


class Retrieval(unittest.TestCase):
    def test_gap_feature_ranks_gap_rules_first(self):
        ranked = retrieval.retrieve('', features=['gap'])
        self.assertEqual(ranked[0][0], 'candle.gap_up_sell')
        self.assertIn('candle.gap_down_buy', [c for c, _, _ in ranked[:2]])

    def test_arabic_term_boosts(self):
        ranked = retrieval.retrieve('شمعة بيعية ذات فجوة علوية', features=['gap'])
        self.assertEqual(ranked[0][0], 'candle.gap_up_sell')

    def test_no_false_retrieval_without_signal(self):
        ranked = retrieval.retrieve('', features=[])
        self.assertEqual(ranked, [])

    def test_evaluate_reports_top_recall(self):
        r = retrieval.evaluate()
        self.assertIn('top1', r); self.assertIn('top3', r); self.assertIn('top5', r)


class Investigation(unittest.TestCase):
    def test_gap_sell_scenario(self):
        r = investigation.run(['gap'], 'شمعة بيعية ذات فجوة علوية', {'side': 'sell'})
        self.assertEqual(r['conclusion'][0]['concept'], 'candle.gap_up_sell')
        self.assertGreater(r['conclusion'][0]['score'], r['conclusion'][1]['score'])

    def test_rejects_unsupported(self):
        r = investigation.run(['gap'])
        concluded = {c['concept'] for c in r['conclusion']}
        self.assertIn('candle.gap_up_sell', concluded)
        self.assertNotIn('zone.buyer', concluded)  # gap carries no zone evidence


if __name__ == '__main__':
    unittest.main()
