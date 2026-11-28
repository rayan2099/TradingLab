import unittest
import tempfile
import sqlite3
import json
from pathlib import Path
from knowledge_v10 import classify, normalize, run

class KnowledgeTests(unittest.TestCase):
    def test_arabic_normalization(self):
        self.assertEqual(normalize("إِيجَابِيَّة"),"ايجابيه")
    def test_social(self):
        self.assertEqual(classify("ما شاء الله تبارك الله")["tier"],"likely_social")
    def test_substantive(self):
        result=classify("حتى يكتمل نموذج الفيكي باترن نحتاج لإغلاق أعلى شمعة الأم")
        self.assertEqual(result["tier"],"high_candidate")
        self.assertIn("bullish_patterns",result["topics"])
    def test_question(self):
        self.assertNotEqual(classify("لماذا لم يغلق أعلى شمعة الكميات؟")["tier"],"high_candidate")
    def test_empty(self):
        self.assertEqual(classify(None)["tier"],"empty")
    def test_split_and_readonly(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            for p in ["benchmark_B001/restricted_answers","benchmark_B001/exam","benchmark_B002/restricted"]:
                (root/p).mkdir(parents=True)
            (root/"benchmark_B001/restricted_answers/answers.json").write_text(json.dumps([{"source_message_id":1,"expert_replies":[{"id":2}]}]))
            (root/"benchmark_B001/exam/charts.json").write_text(json.dumps([{"sha256":"reserved","image_path":"a.jpg"}]))
            (root/"benchmark_B002/restricted/answers.json").write_text("[]")
            db=root/"research.sqlite"
            con=sqlite3.connect(db)
            con.execute("CREATE TABLE messages(id INTEGER,date TEXT,expert TEXT,text TEXT,reply_to INTEGER,photo TEXT,edited TEXT)")
            con.execute("CREATE TABLE images(path TEXT,sha256 TEXT,status TEXT,batch TEXT)")
            con.executemany("INSERT INTO messages VALUES(?,?,?,?,?,?,?)",[
                (1,"2025",None,"",None,"a.jpg",None),
                (2,"2025","Mod","لا بد من اغلاق اعلى الشمعة",1,None,None),
                (3,"2025","Mod","حتى يكتمل النموذج نحتاج اغلاق اعلى شمعة الام",2,None,None),
                (4,"2025",None,"",None,"b.jpg",None),
                (5,"2025","Abu Abdullah","حتى يكتمل نموذج الفيكي باترن نحتاج اغلاق اعلى شمعة الام",4,None,None),
                (6,"2025","Mod","ما شاء الله",None,None,None)])
            con.executemany("INSERT INTO images VALUES(?,?,?,?)",[("a.jpg","reserved","pending",None),("b.jpg","other","pending",None)])
            con.commit();con.close()
            original=db.read_bytes()
            run(root,root/"out")
            self.assertEqual(db.read_bytes(),original)
            report=json.loads((root/"out/coverage.json").read_text())
            self.assertEqual(report["expert_messages"],4)
            self.assertEqual(report["tiers"]["reserved_split"],2)
            self.assertEqual(report["candidate_count"],1)
            self.assertEqual(report["direct_chart_candidates"],1)
            self.assertEqual(report["approved_rules"],0)
            evidence=json.loads((root/"out/candidate_evidence.jsonl").read_text())
            self.assertEqual(evidence["id"],5)
            self.assertEqual(evidence["chart_links"][0]["relationship"],"direct_parent")
if __name__=="__main__": unittest.main()
