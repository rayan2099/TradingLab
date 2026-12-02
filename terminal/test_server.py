import hashlib,json,tempfile,unittest
from pathlib import Path
from server import Lab
class TerminalTest(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        p=Path(self.tmp.name); data=p/'data.json'
        start=1800000000000
        rows=[dict(t=start+i*300000,o=10,h=12,l=9,c=11,v=100) for i in range(6)]
        data.write_text(json.dumps(dict(symbol='AAPL',source='synthetic fixture',sessions=[dict(start=start,end=start+1800000)],rows=rows)))
        self.lab=Lab([dict(market='US',symbol='AAPL',path=str(data),sha256=hashlib.sha256(data.read_bytes()).hexdigest())],start+300000,p/'journal.jsonl')
    def test_closed_frames(self):
        self.assertEqual(len(self.lab.chart('US:AAPL')['bars']),1)
        self.assertEqual(self.lab.chart('US:AAPL',15)['bars'],[])
        self.lab.action(dict(op='advance'));self.lab.action(dict(op='advance'))
        self.assertEqual(len(self.lab.chart('US:AAPL',15)['bars']),1)
    def test_catalog_and_halt(self):
        self.assertEqual(len(self.lab.catalog()),20)
        self.assertFalse(self.lab.readiness()['live_execution'])
        with self.assertRaises(ValueError):self.lab.action(dict(op='live_order'))
        self.lab.action(dict(op='halt'))
        with self.assertRaises(ValueError):self.lab.action(dict(op='advance'))
    def test_intent_not_execution(self):
        r=self.lab.action(dict(op='paper_intent',symbol='US:AAPL'))
        self.assertFalse(r['executed']);self.assertFalse(r['methodology_verified'])
if __name__=='__main__':unittest.main()
