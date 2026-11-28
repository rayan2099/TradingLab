import unittest
import semantic_v08 as s

class SemanticTests(unittest.TestCase):
    def setUp(self):
        self.rules=s.read(s.REGISTRY)
        self.cases=s.read(s.CASES)
    def test_registry_and_cases(self):
        ids=s.validate_registry(self.rules)
        self.assertEqual(len(ids),47)
        self.assertEqual(len(s.validate_cases(self.cases,ids)),25)
    def test_perfect_fixture_not_model(self):
        p=[{"id":c["id"],"assertions":dict(c["assertions"])} for c in self.cases]
        self.assertEqual(s.score(self.cases,p)["accuracy"],1)
        k=next(iter(p[0]["assertions"]))
        p[0]["assertions"][k]=None
        result=s.score(self.cases,p)
        self.assertEqual(result["abstained"],1)
        self.assertLess(result["accuracy"],1)
        p[0]["assertions"][k]=not self.cases[0]["assertions"][k]
        self.assertEqual(s.score(self.cases,p)["wrong"],1)
        p[0]["assertions"][k]=1
        with self.assertRaises(ValueError):s.score(self.cases,p)
    def test_incomplete_duplicate_extra(self):
        p=[{"id":c["id"],"assertions":dict(c["assertions"])} for c in self.cases]
        for bad in (p[:-1],p+[p[0]],p+[{"id":"unknown","assertions":{}}]):
            with self.assertRaises(ValueError):s.score(self.cases,bad)
        p[0]["assertions"]["unexpected"]=True
        with self.assertRaises(ValueError):s.score(self.cases,p)
    def test_duplicate_rule_and_unknown_reference(self):
        self.rules["rules"].append(self.rules["rules"][0])
        with self.assertRaises(ValueError):s.validate_registry(self.rules)
        self.cases[0]["rule_ids"]=["unknown"]
        with self.assertRaises(ValueError):s.validate_cases(self.cases,{"known"})

if __name__=="__main__":unittest.main()
