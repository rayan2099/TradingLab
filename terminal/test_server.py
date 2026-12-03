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
        self.assertFalse(r['accepted'])  # PTDP: no report, no trade intent
    def report(self):
        rep=json.loads((Path(__file__).resolve().parents[1]/'runtime/fixtures/ptdp_synthetic_long.json').read_text())
        rep['header']['symbol']='AAPL';return rep
    def test_intent_with_valid_report_needs_approval(self):
        r=self.lab.action(dict(op='paper_intent',symbol='US:AAPL',ptdp_report=self.report()))
        self.assertFalse(r['accepted']);self.assertFalse(r['executed'])
        last=json.loads((Path(self.tmp.name)/'journal.jsonl').read_text().splitlines()[-1])
        self.assertEqual(last['action'],'paper_intent_rejected');self.assertNotIn('ptdp_report',last['details'])
    def test_intent_with_future_report_rejected(self):
        rep=self.report()
        for k in ('analysis_time','data_cutoff'):rep['header'][k]='2027-06-01T10:00:00+00:00'
        rep['decision']['valid_until']='2027-06-01T11:00:00+00:00'
        r=self.lab.action(dict(op='paper_intent',symbol='US:AAPL',ptdp_report=rep))
        self.assertFalse(r['accepted'])
    def test_incomplete_sip_dataset_is_rejected(self):
        p=Path(self.tmp.name);data=p/'bad_sip.json';start=1801000000000
        rows=[dict(t=start+i*300000,o=10,h=11,l=9,c=10,v=1) for i in (0,2)]
        data.write_text(json.dumps(dict(symbol='AAPL',source='Alpaca historical SIP 5Min; test',sessions=[dict(start=start,end=start+900000)],rows=rows)))
        manifest=[dict(market='US',symbol='AAPL',path=str(data),sha256=hashlib.sha256(data.read_bytes()).hexdigest())]
        with self.assertRaisesRegex(ValueError,'incomplete Alpaca SIP session'):Lab(manifest,start,p/'bad.jsonl')
if __name__=='__main__':unittest.main()
