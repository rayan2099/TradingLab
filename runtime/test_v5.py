import unittest,tempfile
from pathlib import Path
from datetime import date
from test_v4 import Fake
from alpaca_v4 import dataset,WeeklyPlatform
from run_v5 import run_data
from qualification_v5 import evaluate
class V5Tests(unittest.TestCase):
    def setUp(self):self.d=dataset(Fake(),'AAPL',date(2026,11,23),date(2026,11,29))
    def test_no_candidate(self):self.assertEqual(evaluate(WeeklyPlatform(self.d,30),None)['decision'],'ABSTAIN')
    def test_future(self):
        p=WeeklyPlatform(self.d,30)
        with self.assertRaises(ValueError):evaluate(p,{'known_at':p.cutoff+1})
    def test_end_to_end(self):
        with tempfile.TemporaryDirectory() as t:
            r=run_data(self.d,Path(t)/'run');self.assertEqual(r['replay_advances'],50);self.assertEqual(r['integrity_check'],'passed');self.assertFalse(r['approved_for_trading']);self.assertEqual(r['paper_orders'],0);self.assertGreater(r['gates'].get('pattern_geometry:SUPPORTED',0),0);self.assertNotIn('zone:SUPPORTED',r['gates']);print(r)
