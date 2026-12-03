import hashlib,json,tempfile,unittest
from pathlib import Path
from datetime import datetime,timezone,timedelta
from server import Lab,WEIGHTS
from portfolio import COSTS,iso
class OwnerPaperTest(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        p=Path(self.tmp.name);self.start=int(datetime(2026,12,3,8,10,tzinfo=timezone.utc).timestamp()*1000)
        rows=[dict(t=self.start+i*300000,o=88.85,h=89.0,l=88.5,c=88.85,v=10000) for i in range(4)]
        rows[2].update(h=90.0)
        data=p/'data.json';data.write_text(json.dumps(dict(symbol='AAPL',source='synthetic test only',sessions=[dict(start=self.start,end=self.start+1200000)],rows=rows)))
        self.manifest=[dict(market='US',symbol='AAPL',path=str(data),sha256=hashlib.sha256(data.read_bytes()).hexdigest())]
        self.journal=p/'journal.jsonl';self.lab=Lab(self.manifest,self.start+300000,self.journal)
    def proposal(self):
        r=json.loads((Path(__file__).resolve().parents[1]/'runtime/fixtures/ptdp_synthetic_long.json').read_text())
        r['header'].update(symbol='AAPL',currency='USD',market='US',data_source='synthetic test only',analysis_time=iso(self.lab.cutoff),data_cutoff=iso(self.lab.cutoff))
        r['execution_plan'].update(capital=1000/3.75,orders=[dict(price=88.85,qty=2,type='next_open',validity_ar='الافتتاح التالي')])
        r['risk']['costs']=COSTS.copy();r['risk']['claimed']={};r['risk']['stop']['confirm_timeframe']='5m'
        r['decision']['valid_until']=iso(self.lab.cutoff+300000)
        a=dict(version='toa-v1',components={k:dict(score=70,reason_ar='اختبار مصطنع',evidence_ref='fixture',methodology_ref='fixture') for k in WEIGHTS})
        return dict(op='paper_intent',symbol='US:AAPL',ptdp_report=r,opportunity_assessment=a)
    def test_approval_fill_exit(self):
        r=self.lab.action(self.proposal());self.assertTrue(r['accepted'],r['ptdp']['errors']);sha=r['ptdp']['sha256']
        self.assertFalse(self.lab.portfolio.positions)
        with self.assertRaises(ValueError):self.lab.action(dict(op='advance'))
        self.lab.action(dict(op='owner_decision',sha256=sha,choice='approve'))
        self.assertFalse(self.lab.portfolio.positions)
        self.lab.action(dict(op='advance'));self.assertTrue(self.lab.portfolio.positions)
        self.lab.action(dict(op='advance'));self.assertFalse(self.lab.portfolio.positions);self.assertGreater(self.lab.portfolio.closed[0]['pnl'],0)
        self.assertTrue(self.lab.gate.store.verify_chain())
    def test_reject_no_fill(self):
        r=self.lab.action(self.proposal());self.assertTrue(r['accepted'],r['ptdp']['errors'])
        self.lab.action(dict(op='owner_decision',sha256=r['ptdp']['sha256'],choice='reject'))
        self.lab.action(dict(op='advance'));self.assertFalse(self.lab.portfolio.positions)
    def test_auto_requires_analysis(self):
        with self.assertRaises(ValueError):self.lab.action(dict(op='auto_advance'))
        with self.assertRaises(ValueError):self.lab.action(dict(op='agent_done',cutoff=self.lab.cutoff))
        self.lab.action(dict(op='analysis',symbol='US:AAPL',cutoff=self.lab.cutoff,note='اختبار'))
        self.lab.action(dict(op='agent_done',cutoff=self.lab.cutoff))
        self.assertTrue(self.lab.action(dict(op='auto_advance'))['advanced'])
        self.assertTrue(all(b['end']<=self.lab.cutoff for b in self.lab.chart('US:AAPL')['bars']))
    def test_observation_annotations_require_closed_price_match(self):
        cut=self.lab.cutoff
        a=dict(op='analysis',symbol='US:AAPL',cutoff=cut,note='ملاحظة اختبارية',decision='wait',levels=[
            dict(frame=5,price=88.85,bar_end=cut,kind='support',reason_ar='إغلاق شمعة'),
            dict(frame=5,price=88.85,bar_end=cut+300000,kind='trigger',reason_ar='شمعة لاحقة'),
            dict(frame=5,price=999,bar_end=cut,kind='resistance',reason_ar='سعر غير مطابق')])
        self.lab.action(a)
        o=self.lab.observations['US:AAPL']
        self.assertEqual(len(o['levels']),1)
        self.assertEqual(o['rejected_levels'],2)
        self.assertEqual(o['decision'],'wait')
    def test_agent_lifecycle_and_budget(self):
        a=dict(op="agent_status",status="investigating",model="test-model",code=None,cutoff=self.lab.cutoff,calls_used=1,calls_limit=3)
        self.lab.action(a)
        state=self.lab.readiness()["agent_lifecycle"]
        self.assertEqual(state["status"],"investigating")
        self.assertEqual(state["calls_used"],1)
        with self.assertRaises(ValueError):self.lab.action(dict(a,calls_used=4))
        with self.assertRaises(ValueError):self.lab.action(dict(a,cutoff=self.lab.cutoff+300000))
        self.lab.agent_seen-=211
        self.assertEqual(self.lab.readiness()["agent_lifecycle"]["status"],"disconnected")
        self.lab.action(dict(a,status="budget_exhausted",code="call_budget",calls_used=3))
        self.assertEqual(self.lab.readiness()["agent_lifecycle"]["status"],"budget_exhausted")
    def test_missing_assessment_rejected(self):
        a=self.proposal();del a['opportunity_assessment'];self.assertFalse(self.lab.action(a)['accepted'])
    def test_operational_metadata_and_portfolio_metrics(self):
        ready=self.lab.readiness()
        self.assertEqual(ready['data_mode'],'historical')
        self.assertEqual(ready['providers'],['synthetic test only'])
        self.assertFalse(ready['live_feed_connected'])
        stock=next(x for x in self.lab.catalog() if x['symbol']=='US:AAPL')
        self.assertEqual(stock['provider'],'synthetic test only')
        self.assertEqual(stock['last_bar_end'],self.lab.cutoff)
        portfolio=self.lab.portfolio.snapshot()
        self.assertAlmostEqual(portfolio['starting_capital']*portfolio['sar_per_usd'],1000)
        self.assertEqual(portfolio['exposure'],0)
        self.assertEqual(portfolio['planned_risk'],0)
    def test_restart_restores_pending_permit_then_prevents_duplicate_fill(self):
        result=self.lab.action(self.proposal());sha=result['ptdp']['sha256']
        self.lab.action(dict(op='owner_decision',sha256=sha,choice='approve'))
        recovered=Lab(self.manifest,0,self.journal);self.assertTrue(recovered.portfolio.pending)
        recovered.action(dict(op='advance'));self.assertTrue(recovered.portfolio.positions)
        again=Lab(self.manifest,0,self.journal);self.assertFalse(again.portfolio.pending);self.assertTrue(again.portfolio.positions)
        fills=[json.loads(x) for x in self.journal.read_text().splitlines() if json.loads(x)['action']=='paper_fill']
        self.assertEqual(len(fills),1)
    def test_restart_restores_observation_clock_and_halt(self):
        self.lab.action(dict(op='analysis',symbol='US:AAPL',cutoff=self.lab.cutoff,note='اختبار استعادة',decision='wait'))
        cutoff=self.lab.cutoff;recovered=Lab(self.manifest,0,self.journal)
        self.assertEqual(recovered.cutoff,cutoff);self.assertEqual(recovered.observations['US:AAPL']['note'],'اختبار استعادة')
        recovered.action(dict(op='halt'));halted=Lab(self.manifest,0,self.journal)
        self.assertTrue(halted.halted);self.assertTrue(halted.readiness()['halted'])
        with self.assertRaises(ValueError):halted.action(dict(op='advance'))
if __name__=='__main__':unittest.main()
