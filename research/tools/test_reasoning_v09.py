import unittest
from reasoning_v09 import analyze, TESTS
from benchmark_v09 import score, DIMENSIONS

class ReasoningTests(unittest.TestCase):
    def test_regression_cases(self):
        for cid, facts, expected in TESTS:
            with self.subTest(case=cid):
                actual=analyze(facts)
                for k,v in expected.items():
                    self.assertEqual(actual[k],v)
    def test_invalid_observations(self):
        for facts in ({"positive_zone":"yes"},{"unrecognized":True}):
            with self.assertRaises(ValueError):
                analyze(facts)
    def test_gap_ambiguous(self):
        self.assertIsNone(analyze({"boundary_context":"ambiguous"})["boundary"])
    def test_no_entry_without_explicit_checks(self):
        facts={"positive_zone":True,"bullish_pattern_complete":True,
               "intraday_context":True,"conditions_checked":True,
               "negativity_removed":True}
        self.assertNotEqual(analyze(facts)["decision"],"methodology_setup")

class ScoreTests(unittest.TestCase):
    def make(self):
        gold=[{"id":"x","screening":"clean","gold_status":"adjudicated",
               "gradable":{d:True for d in DIMENSIONS},"entry_expected":"not_eligible"}]
        grades=[{"id":"x","grades":{d:"correct" for d in DIMENSIONS},"entry_predicted":"not_eligible"}]
        return gold,grades
    def test_full_score(self):
        g,p=self.make()
        self.assertEqual(score(g,p)["weighted_accuracy"],1)
    def test_false_entry(self):
        g,p=self.make()
        p[0]["entry_predicted"]="eligible"
        p[0]["grades"]["entry"]="wrong"
        self.assertEqual(score(g,p)["false_positive_entries"],1)
        self.assertAlmostEqual(score(g,p)["weighted_accuracy"],.8)
    def test_abstention_penalty(self):
        g,p=self.make()
        p[0]["grades"]["patterns"]="abstain"
        self.assertEqual(score(g,p)["accuracy"]["patterns"],0)
    def test_reject_unscreened(self):
        g,p=self.make()
        g[0]["screening"]="pending"
        with self.assertRaises(ValueError): score(g,p)
    def test_reject_missing(self):
        g,p=self.make()
        with self.assertRaises(ValueError): score(g,[])
    def test_unknown_entry(self):
        g,p=self.make()
        g[0]["gradable"]["entry"]=False
        g[0]["entry_expected"]="unknown"
        p[0]["grades"]["entry"]="unknown"
        self.assertIsNone(score(g,p)["weighted_accuracy"])
if __name__=="__main__":
    unittest.main()
