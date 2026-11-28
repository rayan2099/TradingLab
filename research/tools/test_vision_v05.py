import importlib.util
import json
import pathlib
import tempfile
import unittest
from contextlib import redirect_stdout
from io import StringIO

MODULE = pathlib.Path(__file__).with_name("vision_v05_prepare.py")
spec = importlib.util.spec_from_file_location("v05", MODULE)
v05 = importlib.util.module_from_spec(spec)
spec.loader.exec_module(v05)

class ResearchTests(unittest.TestCase):
    def test_score_distinguishes_abstention_and_error(self):
        with tempfile.TemporaryDirectory() as d:
            a,b = (pathlib.Path(d)/n for n in ("gold.json","pred.json"))
            v05.dump(a,[{"photo_id":1,"name":["A","a"],"kind":"chart"},{"photo_id":2,"name":"B","kind":"chart"},{"photo_id":3,"name":"C","kind":"schematic"}])
            v05.dump(b,[{"photo_id":1,"name":"a","kind":"chart"},{"photo_id":2,"name":None,"kind":"chart"},{"photo_id":3,"name":"D","kind":"chart"}])
            out=StringIO()
            with redirect_stdout(out): v05.score(a,b)
            r=json.loads(out.getvalue())
            self.assertEqual((r["name"]["correct"],r["name"]["wrong"],r["name"]["abstained"]),(1,1,1))
            self.assertEqual(r["kind"]["correct"],2)
    def test_score_rejects_missing_ids(self):
        with tempfile.TemporaryDirectory() as d:
            a,b = (pathlib.Path(d)/n for n in ("gold.json","pred.json"))
            v05.dump(a,[{"photo_id":1}]);v05.dump(b,[])
            with self.assertRaises(ValueError): v05.score(a,b)
    def test_prepare_preserves_long_text_and_parent(self):
        with tempfile.TemporaryDirectory() as d:
            root=pathlib.Path(d)
            import sqlite3
            with sqlite3.connect(root/"research.sqlite") as c:
                c.execute("CREATE TABLE messages(id INTEGER,date TEXT,expert TEXT,text TEXT,reply_to INTEGER,photo TEXT,edited TEXT)")
                c.executemany("INSERT INTO messages VALUES (?,?,?,?,?,?,?)",[(1,"2025",None,"parent",None,None,None),(2,"2025","Mod","أ"*3000,1,None,None),(3,"2025","Abu Abdullah","rule",2,None,None)])
            with redirect_stdout(StringIO()): v05.prepare_text(root,0,1)
            folder=next((root/"v05_prepared").iterdir())
            req=json.loads((folder/"input.jsonl").read_text())
            body=json.loads(req["body"]["input"][1]["content"][0]["text"])
            self.assertEqual(len(body["targets"][0]["text"]),3000)
            self.assertEqual(body["context"][0]["id"],1)
            self.assertEqual(req["custom_id"],"txt-2")
            self.assertEqual(v05.read(folder/"manifest.json")["count"],1)
    def test_visual_integrity_and_header_crop(self):
        from PIL import Image
        import sqlite3
        with tempfile.TemporaryDirectory() as d:
            root=pathlib.Path(d);folder=root/"batches"/"B00002";folder.mkdir(parents=True)
            p=folder/"sample.jpg";Image.new("RGB",(64,64),"white").save(p)
            v05.dump(folder/"manifest.json",[{"path":"photos/sample.jpg","local_file":"sample.jpg","photo_message_ids":[10]}])
            with sqlite3.connect(root/"research.sqlite") as c:
                c.execute("CREATE TABLE images(path TEXT,sha256 TEXT)")
                c.execute("INSERT INTO images VALUES (?,?)",("photos/sample.jpg",v05.sha(p.read_bytes())))
            with redirect_stdout(StringIO()): v05.prepare_visual(root,"B00002")
            job=next((root/"v05_prepared").iterdir())
            req=json.loads((job/"input.jsonl").read_text())
            self.assertEqual(len(req["body"]["input"][1]["content"]),3)
            p.write_bytes(b"tampered")
            with self.assertRaises(ValueError): v05.prepare_visual(root,"B00002")

if __name__=="__main__": unittest.main()
