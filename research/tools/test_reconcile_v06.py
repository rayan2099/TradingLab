import importlib.util
import pathlib
import unittest
import tempfile
import json

spec=importlib.util.spec_from_file_location("r",pathlib.Path(__file__).with_name("reconcile_v06.py"))
r=importlib.util.module_from_spec(spec)
spec.loader.exec_module(r)
class ReconcileTests(unittest.TestCase):
    def test_metadata(self):
        self.assertIsNone(r.ticker("D"))
        self.assertEqual(r.ticker("٤٠٠٩"),"4009")
        self.assertEqual(r.interval("١٥ دقيقة"),"15m")
        self.assertEqual(r.interval("أسبوع"),"1w")
        self.assertIsNone(r.interval("six months"))
        self.assertIsNone(r.interval("6M"))
    def test_nonchart(self):
        x,flags=r.normalize({"kind":"schematic","name":"A","ticker":"4009","interval":"daily"})
        self.assertIsNone(x["name_normalized"])
        self.assertIsNone(x["ticker_normalized"])
        self.assertIsNone(x["interval_normalized"])
        self.assertEqual(len(flags),3)
    def test_claim(self):
        src={1:{"expert":"Mod","text":"المطرقه","reply_to":2}}
        c={"message_id":1,"quote":"المطرقه","interpretation":"conditional","status":"conditional"}
        self.assertEqual(r.claim(c,src,{2})["state"],"pending_semantic_review")
        self.assertEqual(r.claim(c,src,{3})["state"],"pending_link_review")
        self.assertEqual(r.claim(dict(c,quote="المطرحه"),src,{2})["state"],"invalid_source_quote")
        self.assertEqual(r.claim(dict(c,message_id=True),src,{2})["state"],"invalid_id")
        self.assertEqual(r.claim(c,{1:dict(src[1],expert="member")},{2})["state"],"invalid_source_quote")
    def test_duplicate_quarantine(self):
        with tempfile.TemporaryDirectory() as d:
            f=pathlib.Path(d)/"out.jsonl"
            row={"custom_id":"img-1","response":{"status_code":200,"body":{"status":"completed","model":"gpt-5-mini-2025-08-07","output":[{"content":[{"type":"output_text","text":"{}"}]}]}}}
            f.write_text(json.dumps(row)+"\n"+json.dumps(row)+"\n")
            seen,err,_=r.records(f,{"img-1","img-2"})
            self.assertIsNone(seen["img-1"])
            self.assertEqual(len(err),2)
if __name__=="__main__":unittest.main()
