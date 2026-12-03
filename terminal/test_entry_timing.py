"""ABSI-inspired synthetic scheduling tests, not a historical trade label."""
import unittest
from entry_timing import validate,advance
from opportunity_memory import plan,update,prioritize,STEP
def bar(end,o,h,l,c,frame=5):
    return dict(t=end-frame*60000,end=end,o=o,h=h,l=l,c=c,v=100)
def observation(cut):
    return dict(cutoff=cut,decision="wait",levels=[dict(frame=60,price=9.59,bar_end=cut,kind="trigger")],
        timing_steps=[dict(op="close_above",frame=15,price=9.59),dict(op="touch",frame=5,price=9.59),dict(op="bullish_body_engulf",frame=5)])
class TimingTests(unittest.TestCase):
    def test_sequence_matches_confirmation_not_periodic_review(self):
        start=60*60000;m=plan("US:ABSI",observation(start))
        self.assertEqual(len(m["timing_steps"]),3)
        t=start+3*STEP
        m=update(m,[bar(t,9.6,9.9,9.6,9.83)],t,{15:[bar(t,9.5,9.9,9.5,9.83,15)]})
        self.assertEqual(m["timing_index"],1)
        self.assertEqual(m["state"],"tracking")
        t+=3*STEP
        prev=bar(t,9.7,9.75,9.49,9.49)
        m=update(m,[prev],t,{5:[prev]})
        self.assertEqual(m["timing_index"],2)
        t+=STEP;cur=bar(t,9.49,9.68,9.47,9.67)
        # Use a strictly engulfing synthetic body (close above preceding open).
        cur["c"]=9.72;cur["h"]=9.73
        m=update(m,[prev,cur],t,{5:[prev,cur]})
        self.assertTrue(m["timing_completed"])
        self.assertEqual(m["last_event"],t)
        self.assertEqual(m["state"],"review_due")
        self.assertEqual(prioritize({"candidates":[]},{"US:ABSI":m},{},t,t)[0]["priority"],200)
    def test_equality_not_confirmation(self):
        start=60*60000;m=plan("US:TE",dict(cutoff=start,decision="wait",levels=[dict(frame=5,price=1.33,bar_end=start,kind="trigger")],timing_steps=[dict(op="close_above",frame=5,price=1.33)]))
        t=start+STEP
        m=update(m,[bar(t,1.30,1.33,1.30,1.33)],t)
        self.assertEqual(m["timing_index"],0)
        t+=STEP
        m=update(m,[bar(t,1.33,1.34,1.32,1.34)],t)
        self.assertTrue(m["timing_completed"])
    def test_native_frame_and_distinct_cutoffs(self):
        start=60*60000;m=plan("US:ABSI",observation(start));t=start+STEP
        b=bar(t,9.5,10,9.5,9.8)
        self.assertEqual(update(m,[b],t,{5:[b]})["timing_index"],0)
        t=start+3*STEP;b=bar(t,9.5,10,9.5,9.8,15)
        m=advance(m,{15:[b]},t)
        self.assertEqual(advance(m,{5:[bar(t,9.5,10,9.5,9.8)]},t)["timing_index"],1)
    def test_ungrounded_price_rejected(self):
        self.assertEqual(validate([dict(op="close_above",frame=5,price=999)],[]),[])
    def test_future_bar_rejected(self):
        start=60*60000;m=plan("US:ABSI",observation(start));t=start+STEP
        with self.assertRaises(ValueError):advance(m,{15:[bar(t+STEP,9,10,9,10,15)]},t)
    def test_completed_priority_beats_expiry(self):
        s={"candidates":[]};m=dict(symbol="US:Z",state="review_due",timing_completed=True,last_event=20,events=[])
        other=dict(symbol="US:A",state="expired",last_event=1,events=[])
        self.assertEqual(prioritize(s,{"US:Z":m,"US:A":other},{},20,20,limit=1)[0]["symbol"],"US:Z")
if __name__=="__main__":unittest.main()
