import unittest, json, copy
from pathlib import Path
from platform_v3 import ScheduledPlatform
from qualification_v3 import investigate
from terminal import STEP

class TestV3(unittest.TestCase):
    def setUp(self):
        self.d=json.loads((Path(__file__).parent/'exam_data/v3_sample.json').read_text())
    def make(self,d=None,start=28):
        d=d or self.d;return ScheduledPlatform(d['rows'],d['symbol'],d['sessions'],start,d['source'])
    def test_generic_symbol(self):
        d=copy.deepcopy(self.d);d['symbol']='TEST:OTHER';self.assertEqual(self.make(d).state()['symbol'],'TEST:OTHER')
    def test_gap_rejected(self):
        d=copy.deepcopy(self.d);d['rows'].pop(4)
        with self.assertRaises(ValueError):self.make(d)
    def test_future_isolation(self):
        p=self.make()
        for f in (5,15,60,1440,10080):self.assertTrue(all(b['end']<=p.cutoff for b in p.read_frame(f)))
        self.assertEqual(len(p.read_frame(1440)),0)
        self.assertEqual(len(p.read_frame(10080)),0)
    def test_daily_closes(self):
        p=self.make(start=78);b=p.read_frame(1440)[0];self.assertEqual(b['v'],sum(x['v'] for x in self.d['rows']));self.assertEqual(b['c'],self.d['rows'][-1]['c'])
    def test_invalid_volume(self):
        d=copy.deepcopy(self.d);d['rows'][0]['v']=-1
        with self.assertRaises(ValueError):self.make(d)
    def test_volume_evidence_not_label(self):
        p=self.make();b=p.read_frame(5)[-1];e=investigate(p,dict(frame=5,t=b['t'],known_at=b['end'],reference=b['c'],course_rule='pattern.engulf_bull'));self.assertEqual(e['volume']['prior_count'],20);self.assertIsNone(e['volume']['expert_classification']);self.assertIsNone(e['zone']['eligible']);self.assertIsNone(e['obstructions']['clearance'])
    def test_future_candidate_rejected(self):
        p=self.make();b=self.d['rows'][30]
        with self.assertRaises(ValueError):investigate(p,dict(frame=5,t=b['t'],known_at=b['t']+STEP,reference=b['c'],course_rule='pattern.engulf_bull'))
    def test_no_candidate(self):self.assertEqual(investigate(self.make(),None),{'status':'no_candidate'})
    def test_navigation(self):
        p=self.make();p.switch(15);b=p.bars()[-1];p.pan(b['t']);self.assertEqual(p.inspect(b['t']),b);p.advance();self.assertEqual(p.cut,29)
