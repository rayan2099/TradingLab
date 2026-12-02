import unittest,tempfile,json
from pathlib import Path
from practical import Practical,MAX_ADVANCES,FRAMES,Cloud,IncompleteResponse,MAX_OUTPUT,RECOVERY_OUTPUT
from adaptive import ContextPlatform
from terminal import DAYS,stamp,STEP
class TestPractical(unittest.TestCase):
 def setUp(self):
  self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
  rows=[dict(t=t,o=100,h=101,l=99,c=100,v=100) for d in DAYS for t in range(stamp(d,9,30),stamp(d,16,0),STEP)]
  self.p=ContextPlatform(rows,'synthetic',156);self.a=Practical(self.p,Path(self.tmp.name)/'run',lambda _:None)
 def action(self,a,args):return dict(action=a,args=args,reason='test',rule_ids=[],evidence_ids=[])
 def test_navigation(self):
  for f in FRAMES:self.a.act(self.action('view',dict(frame=f,window=36)))
  self.assertEqual(self.a.frames_seen,set(FRAMES));self.assertTrue(all(b['end']<=self.p.cutoff for f in FRAMES for b in self.p.read_frame(f)))
 def test_advance_budget(self):
  for _ in range(MAX_ADVANCES//3):self.a.act(self.action('advance',{'n':3}))
  if MAX_ADVANCES%3:self.a.act(self.action('advance',{'n':MAX_ADVANCES%3}))
  with self.assertRaises(ValueError):self.a.act(self.action('advance',{'n':1}))
  self.assertEqual(self.a.advances,MAX_ADVANCES)
 def test_invalid_evidence(self):
  r=self.action('finish',{});r['evidence_ids']=['invented'];self.assertRaises(ValueError,self.a.validate,r)
 def test_future_inspection(self):
  with self.assertRaises(ValueError):self.a.act(self.action('inspect',{'t':self.p.cutoff}))
 def test_stop_first(self):
  self.a.pending_order=dict(kind='open',stop=99.5,target=100.5,candidate_id='synthetic')
  self.a.next_bar();self.assertEqual(self.a.trades[0]['exit_reason'],'stop_first_if_ambiguous');self.assertLess(self.a.trades[0]['net_usd'],0)
 def test_gap_reject(self):
  self.a.pending_order=dict(kind='open',stop=101,target=102,candidate_id='synthetic');self.a.next_bar();self.assertIsNone(self.a.pos);self.assertFalse(self.a.trades)
 def test_no_authorization(self):self.assertFalse(self.a.save(True)['approved_for_trading'])
 def test_recovery_same_payload(self):
  c=Cloud.__new__(Cloud);c.recoveries=0;calls=[]
  def req(payload,limit):
   calls.append((payload,limit))
   if len(calls)==1:raise IncompleteResponse('length')
   return {'ok':True}
  c.request=req;payload={'cut':156};self.assertEqual(c(payload),{'ok':True});self.assertEqual(calls,[(payload,MAX_OUTPUT),(payload,RECOVERY_OUTPUT)]);self.assertEqual(c.recoveries,1)
 def test_second_incomplete_stops(self):
  c=Cloud.__new__(Cloud);c.recoveries=0
  def req(payload,limit):raise IncompleteResponse('length')
  c.request=req;self.assertRaises(IncompleteResponse,c,{});self.assertEqual(c.recoveries,1)
 def test_historical_inspection(self):
  b=self.p.bars()[-2];self.a.act(self.action('inspect',{'t':b['t']}));d=self.a.obs[self.a.last];self.assertFalse(d['is_latest_available']);self.assertEqual(d['age_seconds'],STEP/1000);self.assertEqual(d['latest_available_closed'],self.p.bars()[-1])
 def test_retry_budget_gate(self):
  from practical import MAX_CALLS
  c=Cloud.__new__(Cloud);c.calls=MAX_CALLS;c.reserve=0
  self.assertRaisesRegex(ValueError,'budget',c.request,{},RECOVERY_OUTPUT)
 def test_daily_updates_without_future(self):
  from terminal import group
  hist=[dict(b) for b in group(self.p._rows,78,1440)]
  p=ContextPlatform(self.p._rows,'synthetic',155,hist)
  self.assertEqual(len(p.read_frame(1440)),1)
  p.advance()
  self.assertEqual(len(p.read_frame(1440)),2)
  self.assertTrue(all(b['end']<=p.cutoff for b in p.read_frame(1440)))
 def test_scan_cache(self):
  self.a.act(self.action('scan',{}));self.a.act(self.action('scan',{}))
  self.assertEqual(len(self.a.scan_cache),1)
  self.a.next_bar();self.a.act(self.action('scan',{}))
  self.assertEqual(len(self.a.scan_cache),2)
 def test_repeat_inspection_reuse(self):
  b=self.p.bars()[-2]
  for _ in range(2):self.a.act(self.action('inspect',{'t':b['t']}))
  self.assertTrue(self.a.obs[self.a.last]['inspection_reused'])
  self.assertEqual(len(self.a.inspection_cache),1)
 def test_calendar_week(self):
  from datetime import date,timedelta
  hist=[]
  for i in range(5):
   d=(date(2026,11,16)+timedelta(days=i)).isoformat()
   hist.append(dict(t=stamp(d,9,30),end=stamp(d,16,0),o=100,h=101,l=99,c=100,v=100,short_session_bar=False))
  p=ContextPlatform(self.p._rows,'synthetic',156,hist)
  w=p.read_frame(10080)
  self.assertEqual(len(w),1)
  self.assertEqual(w[0]['v'],500)
  self.assertEqual(w[0]['end'],hist[-1]['end'])
 def test_sequential_shadow_fills(self):
  for cid in ('a','b'):
   self.a.pending_order=dict(kind='open',stop=99.5,target=100.5,candidate_id=cid)
   self.a.next_bar()
  self.assertEqual([t['candidate_id'] for t in self.a.trades],['a','b'])
  self.assertIsNone(self.a.pos)
if __name__=='__main__':unittest.main()
