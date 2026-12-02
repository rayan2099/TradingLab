"""Tests for the organized teacher terminology (glossary.py)."""
import unittest

import glossary as G


class GlossaryStructure(unittest.TestCase):
    def test_categories_present(self):
        for c in ('principles', 'zones_buying', 'zones_selling', 'candles_positive',
                  'candles_negative', 'patterns_bearish', 'patterns_bullish', 'volume', 'method'):
            self.assertIn(c, G.GLOSSARY)

    def test_entries_have_arabic_and_english(self):
        for cat in G.GLOSSARY.values():
            for e in cat:
                self.assertTrue(e.get('ar'), e)
                self.assertTrue(e.get('en'), e)
                self.assertIn('lesson', e)

    def test_total_coverage(self):
        total = sum(len(v) for v in G.GLOSSARY.values())
        self.assertGreaterEqual(total, 40)  # a meaningful glossary


class TermMappings(unittest.TestCase):
    def test_key_mappings(self):
        self.assertIn('المسار الصاعد', G.terms_for('zone.uptrend'))
        self.assertIn('المسار الهابط', G.terms_for('zone.downtrend'))
        self.assertIn('القيعان السابقة', G.terms_for('zone.prior_low'))
        self.assertIn('الشمعة الابتلاعية الإيجابية', G.terms_for('pattern.engulf_bull'))
        self.assertIn('الفيكي باترن', G.terms_for('pattern.fakey'))
        self.assertIn('الإنسايد بار', G.terms_for('pattern.inside'))
        self.assertIn('الاختراق الوهمي', G.terms_for('pattern.false_breakout'))

    def test_no_invented_rules(self):
        # every rule id used must exist in the registry
        import evidence_v52 as ev
        for cat in G.GLOSSARY.values():
            for e in cat:
                if e.get('rule'):
                    self.assertIn(e['rule'], ev.RULE_BY_ID, e)

    def test_lookup_helpers(self):
        self.assertEqual(G.entry_for_rule('zone.uptrend')['lesson'], 1)
        self.assertEqual(G.entry_for_rule('volume.high')['ar'], 'بار كميات عالي جداً')


if __name__ == '__main__':
    unittest.main()
