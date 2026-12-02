import unittest,json,tempfile
from pathlib import Path
from datetime import date
from alpaca_v4 import Alpaca,WeeklyPlatform,dataset,iso
from run_v4 import run
from terminal import STEP
class Fake(Alpaca):
    def __init__(self):self.calls=[]
    def get(self,path,p):
        self.calls.append((path,dict(p)))
        if path=='calendar':return [{'date':'2026-11-23','open':'09:30','close':'16:00'},{'date':'2026-11-27','open':'09:30','close':'13:00'}]
        s=p['symbols'];fixture=json.loads((Path(__file__).parent/'exam_data/v3_sample.json').read_text());r=fixture['rows'];base=r[0]['t'];start=base+4*86400000
        rows=[dict(b,t=iso(b['t'])) for b in r] if 'page_token' not in p else [dict(b,t=iso(start+i*STEP)) for i,b in enumerate(r[:42])]
        return {'bars':{s:rows},'next_page_token':'next' if 'page_token' not in p else None}
class Tests(unittest.TestCase):
    def setUp(self):self.c=Fake();self.a=date(2026,11,23);self.b=date(2026,11,29)
    def test_pagination_and_early_close(self):
        d=dataset(self.c,'AAPL',self.a,self.b);self.assertEqual(len(d['rows']),120);self.assertEqual(self.c.calls[-1][1]['page_token'],'next');self.assertEqual(self.c.calls[-1][1]['feed'],'iex')
    def test_weekly_no_lookahead(self):
        d=dataset(self.c,'AAPL',self.a,self.b);p=WeeklyPlatform(d,119);self.assertEqual(p.read_frame(10080),[]);p.advance();self.assertEqual(len(p.read_frame(10080)),1);self.assertEqual(len(p.read_frame(1440)),2)
    def test_gap_rejected(self):
        d=dataset(self.c,'AAPL',self.a,self.b);d['rows'].pop(0)
        with self.assertRaises(ValueError):WeeklyPlatform(d,1)
    def test_end_to_end(self):
        with tempfile.TemporaryDirectory() as t:
            r=run(self.c,'AAPL',self.a,self.b,Path(t)/'AAPL');self.assertEqual(r['replay_advances'],50);self.assertEqual(r['integrity_check'],'passed');self.assertFalse(r['approved_for_trading'])
    def test_partial_week_rejected(self):
        with self.assertRaises(ValueError):dataset(self.c,'AAPL',self.a,date(2026,11,27))
