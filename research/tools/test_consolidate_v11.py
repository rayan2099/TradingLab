import unittest
from split_audit_v11 import audit_score
from consolidate_v11 import consolidate

class V11Tests(unittest.TestCase):
    def test_weighted_audit(self):
        d={"strata":[{"expert":"Mod","tier":"high_candidate","population":100,"sample":2},
                     {"expert":"Mod","tier":"unclassified","population":200,"sample":2}]}
        s=[{"id":i,"expert":"Mod","tier":tier,"label":label,"reviewer":"reviewer"}
           for i,(tier,label) in enumerate([("high_candidate","substantive"),("high_candidate","not_substantive"),
            ("unclassified","substantive"),("unclassified","not_substantive")])]
        r=audit_score(d,s)
        self.assertAlmostEqual(r["precision_known"],.5)
        self.assertAlmostEqual(r["recall_known"],1/3)
        with self.assertRaises(ValueError): audit_score(d,s[:-1])
    def test_consolidation(self):
        e=[{"id":1,"text":"لا يكفي الوصول للمنطقة","expert":"Mod","date":"2025"}]
        reg={"rules":[{"id":"method.entry"}]}
        rule={"term":"الدخول","condition":"الوصول للمنطقة","conclusion":"لا يكفي للدخول","qualification":"نحتاج تأكيد","scope":"example","quote":"لا يكفي الوصول للمنطقة","course_rule_ids":["method.entry"],"relationship":"supports"}
        rev=[{"message_id":1,"disposition":"candidate_rules","reviewer":"reviewer","rules":[rule]}]
        r=consolidate(e,rev,reg)
        self.assertEqual(r["approved_rules"],0)
        self.assertEqual(r["candidate_rules"][0]["source_message_id"],1)
        rule["quote"]="fabricated"
        with self.assertRaises(ValueError): consolidate(e,rev,reg)
if __name__=="__main__": unittest.main()
