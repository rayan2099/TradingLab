import unittest,tempfile,json
from pathlib import Path
from datetime import date
from test_v4 import Fake
from alpaca_v4 import dataset,WeeklyPlatform
from run_v51 import Investigator
from semantic_v51 import GATES,validate,investigate
from agent import digest

def conclusion(ref='initial'):
    return {'action':'conclude','gates':{g:{'state':'UNKNOWN','rules':['method.entry'],'evidence':[ref],'reason':'Not established'} for g in GATES}}
class V51Tests(unittest.TestCase):
    def test_unknown_ref(self):
        with self.assertRaises(ValueError):validate(conclusion('invented'),{'initial':{}})
    def test_missing_gate(self):
        a=conclusion();del a['gates']['zone']
        with self.assertRaises(ValueError):validate(a,{'initial':{}})
    def test_model_navigation_and_no_orders(self):
        d=dataset(Fake(),'AAPL',date(2026,11,23),date(2026,11,29));p=WeeklyPlatform(d,70);calls=[]
        def ask(payload):
            calls.append(payload)
            if 'frame_15' not in payload['evidence']:return {'action':'inspect','frame':15}
            self.assertTrue(all(b['end']<=payload['cutoff'] for b in payload['evidence']['frame_15']['bars']))
            return conclusion('frame_15')
        with tempfile.TemporaryDirectory() as t:
            a=Investigator(p,Path(t)/'run',(),50,ask=ask,case_limit=2)
            while not a.done:a.step()
            self.assertEqual(len(a.proposals),2);self.assertEqual(len(calls),4);self.assertTrue(all(x['status']=='proposal' and not x['approved_for_trading'] for x in a.proposals));self.assertEqual(a.advanced,50)
            prev=None
            for i,line in enumerate((a.out/'events.jsonl').read_text().splitlines(),1):
                e=json.loads(line);h=e.pop('sha256');self.assertEqual(e['seq'],i);self.assertEqual(e['prev_sha256'],prev);self.assertEqual(digest(e),h);prev=h
            self.assertEqual(json.loads((a.out/'report.json').read_text())['event_chain_head'],prev)
    def test_invalid_navigation_fails_closed(self):
        d=dataset(Fake(),'AAPL',date(2026,11,23),date(2026,11,29));p=WeeklyPlatform(d,70)
        with tempfile.TemporaryDirectory() as t:
            a=Investigator(p,Path(t)/'run',(),1,ask=lambda _: {'action':'inspect','frame':999},case_limit=1)
            while not a.done:a.step()
            self.assertEqual(a.proposals[0]['status'],'failed_closed')
